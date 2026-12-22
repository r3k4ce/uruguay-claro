import { useCallback, useEffect, useState } from "react";
import {
  fetchTcr,
  fetchUaip,
  type TcrItem,
  type UaipItem,
  type UaipReservadaItem,
} from "../api/legacy";
import type { OfficialDocRequest } from "../components/OfficialDocModal";
import { fmtInt, safeUrl } from "../lib/format";
import { buildAssistantHref } from "../router";

type ControlTab = "tcr" | "uaip" | "reservada";

function TcrPanel({
  onOpenDoc,
  onNavigate,
}: {
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  const [q, setQ] = useState("");
  const [org, setOrg] = useState("");
  const [urgente, setUrgente] = useState(false);
  const [items, setItems] = useState<TcrItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const search = useCallback((nextQ: string, nextOrg: string, nextUrg: boolean): void => {
    setLoading(true);
    setError("");
    fetchTcr({ q: nextQ, organismo: nextOrg, soloUrgente: nextUrg, limit: 15 })
      .then((res) => setItems(res.items ?? []))
      .catch(() => setError("No se pudieron cargar las resoluciones del TCR en este momento."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        search("", "", false);
      }
    });
    return () => {
      active = false;
    };
  }, [search]);

  return (
    <div className="surface-card parl-panel">
      <div>
        <h2 className="surface-title">Resoluciones del Tribunal de Cuentas (TCR)</h2>
        <p className="surface-muted">
          Consultá resoluciones recientes, observaciones y actuaciones sobre organismos públicos.
        </p>
      </div>
      <form
        style={{ display: "flex", flexDirection: "column", gap: 10 }}
        onSubmit={(e) => {
          e.preventDefault();
          search(q.trim(), org.trim(), urgente);
        }}
      >
        <div className="inline-bar">
          <input
            type="search"
            className="input-modern"
            placeholder="Tema o expediente (ej.: licitación, contrato, rendición)…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <input
            type="search"
            className="input-modern"
            placeholder="Organismo (opcional, ej.: Intendencia, ANEP)…"
            value={org}
            onChange={(e) => setOrg(e.target.value)}
          />
          <button type="submit" className="btn-primary-modern">
            Buscar
          </button>
        </div>
        <label
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 8,
            fontSize: 13.5,
            color: "var(--ink-secondary)",
            cursor: "pointer",
          }}
        >
          <input
            type="checkbox"
            checked={urgente}
            onChange={(e) => {
              setUrgente(e.target.checked);
              search(q.trim(), org.trim(), e.target.checked);
            }}
            style={{ width: 16, height: 16, accentColor: "var(--accent)" }}
          />
          <span>Solo resoluciones urgentes</span>
        </label>
      </form>
      <div className="parl-list">
        {loading ? (
          <>
            <div className="skeleton skeleton-card" />
            <div className="skeleton skeleton-card" />
          </>
        ) : error ? (
          <p className="surface-muted" style={{ margin: 0 }}>
            {error}
          </p>
        ) : items.length === 0 ? (
          <div className="parl-item">
            <div className="parl-item-title">
              Sin resoluciones coincidentes en el listado reciente.
            </div>
            <div className="parl-item-links">
              <button
                type="button"
                className="btn-text-accent"
                onClick={() =>
                  onNavigate(
                    buildAssistantHref(
                      `Buscá resoluciones del Tribunal de Cuentas (TCR) sobre "${q.trim() || org.trim() || "observaciones recientes"}".`,
                      "all",
                    ),
                  )
                }
              >
                Buscar en el Asistente →
              </button>
            </div>
          </div>
        ) : (
          items.map((it, idx) => {
            const href = safeUrl(it.url);
            return (
              <article key={`${it.titulo}-${idx}`} className="parl-item">
                <div className="parl-item-meta">
                  {it.fecha || "Fecha s/d"}
                  {it.es_pdf ? " · Documento oficial" : ""}
                </div>
                <div className="parl-item-title">{it.titulo}</div>
                <div className="parl-item-links">
                  {it.url ? (
                    <button
                      type="button"
                      className="btn-outline-modern doc-mini-btn"
                      onClick={() =>
                        onOpenDoc({ url: it.url ?? "", title: it.titulo, kicker: "TCR", scope: "all" })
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
                          `Explicame en lenguaje claro qué trata y qué resuelve esta actuación del Tribunal de Cuentas: "${it.titulo}".`,
                          "all",
                        ),
                      )
                    }
                  >
                    Explicar resolución →
                  </button>
                  {href !== "#" ? (
                    <a href={href} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
                      Original ↗
                    </a>
                  ) : null}
                </div>
              </article>
            );
          })
        )}
      </div>
    </div>
  );
}

function UaipPanel({
  onOpenDoc,
  onNavigate,
}: {
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  const [q, setQ] = useState("");
  const [tipo, setTipo] = useState("todos");
  const [items, setItems] = useState<UaipItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const search = useCallback((nextQ: string, nextTipo: string): void => {
    setLoading(true);
    setError("");
    fetchUaip({ q: nextQ, tipo: nextTipo, limit: 12 })
      .then((res) => setItems(res.items ?? []))
      .catch(() => setError("No se pudo consultar la UAIP en este momento."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        search("", "todos");
      }
    });
    return () => {
      active = false;
    };
  }, [search]);

  return (
    <div className="surface-card parl-panel">
      <div>
        <h2 className="surface-title">Normativa, resoluciones y dictámenes (UAIP)</h2>
        <p className="surface-muted">
          Criterios oficiales sobre acceso a la información pública (Ley 18.381).
        </p>
      </div>
      <form
        className="inline-bar"
        onSubmit={(e) => {
          e.preventDefault();
          search(q.trim(), tipo);
        }}
      >
        <input
          type="search"
          className="input-modern"
          placeholder="Ej.: plazos, silencio positivo, datos personales…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          className="input-modern"
          style={{ maxWidth: 170 }}
          value={tipo}
          onChange={(e) => setTipo(e.target.value)}
        >
          <option value="todos">Todos los tipos</option>
          <option value="resolucion">Resolución</option>
          <option value="dictamen">Dictamen</option>
          <option value="normativa">Normativa</option>
        </select>
        <button type="submit" className="btn-primary-modern">
          Buscar
        </button>
      </form>
      <div className="parl-list">
        {loading ? (
          <div className="skeleton skeleton-card" />
        ) : error ? (
          <p className="surface-muted" style={{ margin: 0 }}>
            {error}
          </p>
        ) : items.length === 0 ? (
          <p className="surface-muted" style={{ margin: 0 }}>
            Sin resultados en la normativa de la UAIP.
          </p>
        ) : (
          items.map((it, idx) => {
            const href = safeUrl(it.url);
            return (
              <article key={`${it.titulo}-${idx}`} className="parl-item">
                <div className="parl-item-meta">{it.tipo || "Normativa"}</div>
                <div className="parl-item-title">{it.titulo}</div>
                {it.extracto ? <p className="bjn-excerpt">{it.extracto}</p> : null}
                <div className="parl-item-links">
                  {it.url ? (
                    <button
                      type="button"
                      className="btn-outline-modern doc-mini-btn"
                      onClick={() =>
                        onOpenDoc({ url: it.url ?? "", title: it.titulo, kicker: "UAIP", scope: "leyes" })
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
                          `Explicame en lenguaje claro el criterio de la UAIP en "${it.titulo}".`,
                          "leyes",
                        ),
                      )
                    }
                  >
                    Explicar en claro →
                  </button>
                  {href !== "#" ? (
                    <a href={href} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
                      Original ↗
                    </a>
                  ) : null}
                </div>
              </article>
            );
          })
        )}
      </div>
    </div>
  );
}

function ReservadaPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<UaipReservadaItem[]>([]);
  const [meta, setMeta] = useState(
    "Consultá qué organismos declararon información como reservada y por qué resolución.",
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const search = useCallback((nextQ: string): void => {
    setLoading(true);
    setError("");
    fetchUaip({ q: nextQ, tipo: "reservada", incluirReservada: true, limit: 15 })
      .then((res) => {
        setItems(res.informacion_reservada ?? []);
        if (res.total_reservada !== undefined) {
          setMeta(
            `${fmtInt(res.total_reservada)} registros de información declarada reservada${nextQ ? ` para "${nextQ}"` : ""}.`,
          );
        }
      })
      .catch(() => setError("No se pudo cargar el registro de información reservada."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        search("");
      }
    });
    return () => {
      active = false;
    };
  }, [search]);

  return (
    <div className="surface-card parl-panel">
      <div>
        <h2 className="surface-title">Registro de información reservada</h2>
        <p className="surface-muted">{meta}</p>
      </div>
      <form
        className="inline-bar"
        onSubmit={(e) => {
          e.preventDefault();
          search(q.trim());
        }}
      >
        <input
          type="search"
          className="input-modern"
          placeholder="Ej.: Ministerio del Interior, ANCAP, UTE, salud…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <button type="submit" className="btn-primary-modern">
          Buscar
        </button>
      </form>
      <div className="parl-list">
        {loading ? (
          <div className="skeleton skeleton-card" />
        ) : error ? (
          <p className="surface-muted" style={{ margin: 0 }}>
            {error}
          </p>
        ) : items.length === 0 ? (
          <p className="surface-muted" style={{ margin: 0 }}>
            Sin registros de información reservada para &quot;{q}&quot;.
          </p>
        ) : (
          items.map((r, idx) => {
            const orgName = r.organismo ?? r.inciso ?? "Organismo";
            const tema = r.contenido_tematico ?? r.reserva ?? "Información clasificada";
            const periodo = r.anio_informe
              ? ` · ${r.mes_informe ? `${r.mes_informe}/` : ""}${r.anio_informe}`
              : "";
            const resTxt = r.resolucion ? ` · Res. ${r.resolucion}` : "";
            return (
              <article key={`${orgName}-${idx}`} className="parl-item">
                <div className="parl-item-meta">
                  {orgName}
                  {periodo}
                  {resTxt}
                </div>
                <div className="parl-item-title">{tema}</div>
                {r.comentarios ? <div className="parl-item-meta">{r.comentarios}</div> : null}
                <div className="parl-item-links">
                  <button
                    type="button"
                    className="btn-text-accent"
                    onClick={() =>
                      onNavigate(
                        buildAssistantHref(
                          `Explicame en lenguaje claro por qué ${orgName} puede declarar reservada la información sobre "${tema}" y cómo puedo reclamar si no corresponde según la Ley 18.381.`,
                          "leyes",
                        ),
                      )
                    }
                  >
                    Consultar en el asistente →
                  </button>
                </div>
              </article>
            );
          })
        )}
      </div>
    </div>
  );
}

export function ControlPage({
  onNavigate,
  onOpenDoc,
}: {
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const [tab, setTab] = useState<ControlTab>("tcr");
  const [visited, setVisited] = useState<ReadonlySet<ControlTab>>(() => new Set(["tcr"]));

  function selectTab(next: ControlTab): void {
    setTab(next);
    setVisited((prev) => (prev.has(next) ? prev : new Set([...prev, next])));
  }

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">TCR y UAIP</h1>
          <p className="explorer-subtitle">
            Resoluciones del Tribunal de Cuentas, dictámenes de la UAIP y registro de información
            reservada.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn-outline-modern"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  "Explicame cómo funcionan las observaciones y reiteraciones de gasto del Tribunal de Cuentas en Uruguay.",
                  "leyes",
                ),
              )
            }
          >
            Cómo funcionan las reiteraciones →
          </button>
          <button
            type="button"
            className="btn-outline-modern"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  "¿Cómo hacer una solicitud de acceso a la información pública (Ley 18.381) en Uruguay y qué plazos aplican?",
                  "leyes",
                ),
              )
            }
          >
            Cómo pedir información pública →
          </button>
        </div>
      </header>

      <div className="seg-tabs" role="tablist" aria-label="Organismos de control">
        <button
          type="button"
          className={`seg-tab${tab === "tcr" ? " is-active" : ""}`}
          role="tab"
          aria-selected={tab === "tcr"}
          onClick={() => selectTab("tcr")}
        >
          <span>Tribunal de Cuentas</span>
        </button>
        <button
          type="button"
          className={`seg-tab${tab === "uaip" ? " is-active" : ""}`}
          role="tab"
          aria-selected={tab === "uaip"}
          onClick={() => selectTab("uaip")}
        >
          <span>UAIP · Normativa</span>
        </button>
        <button
          type="button"
          className={`seg-tab${tab === "reservada" ? " is-active" : ""}`}
          role="tab"
          aria-selected={tab === "reservada"}
          onClick={() => selectTab("reservada")}
        >
          <span>Información reservada</span>
        </button>
      </div>

      {visited.has("tcr") ? (
        <div hidden={tab !== "tcr"}>
          <TcrPanel onOpenDoc={onOpenDoc} onNavigate={onNavigate} />
        </div>
      ) : null}
      {visited.has("uaip") ? (
        <div hidden={tab !== "uaip"}>
          <UaipPanel onOpenDoc={onOpenDoc} onNavigate={onNavigate} />
        </div>
      ) : null}
      {visited.has("reservada") ? (
        <div hidden={tab !== "reservada"}>
          <ReservadaPanel onNavigate={onNavigate} />
        </div>
      ) : null}
    </>
  );
}
