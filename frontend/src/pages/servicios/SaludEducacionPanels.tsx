import { useCallback, useEffect, useState } from "react";
import { fetchServicios } from "../../api/legacy";
import type { OfficialDocRequest } from "../../components/OfficialDocModal";
import { fmtInt, safeUrl } from "../../lib/format";
import { buildAssistantHref } from "../../router";

interface SaludCoberturaResponse {
  total_pias?: number;
  prestaciones?: Array<{
    nombre: string;
    sinonimo?: string;
    tipo?: string;
    especialidad?: string;
    cobertura_snis?: string;
    fnr_o_prestador?: string;
  }>;
  ftm_actualizaciones?: Array<{ titulo: string; url?: string }>;
}

interface AnepResponse {
  totales_por_subsistema?: Record<string, number>;
  centros?: Array<{
    nombre?: string;
    subsistema?: string;
    departamento?: string;
    localidad?: string;
    barrio?: string;
    direccion?: string;
    telefono?: string;
    correo?: string;
  }>;
}

function SaludCoberturaBody({
  data,
  q,
  onNavigate,
  onOpenDoc,
}: {
  data: SaludCoberturaResponse | null;
  q: string;
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const items = data?.prestaciones ?? [];
  const ftm = data?.ftm_actualizaciones ?? [];
  return (
    <>
      <p className="semana-meta" style={{ margin: "0 0 8px" }}>
        {fmtInt(data?.total_pias ?? 0)} prestaciones en el catálogo oficial del PIAS
        {q.trim() ? ` para "${q.trim()}"` : ""}.
      </p>
      <div className="parl-list">
        {items.length === 0 ? (
          <p className="surface-muted" style={{ margin: 0 }}>
            Sin coincidencias en el PIAS para &quot;{q}&quot;.
          </p>
        ) : (
          items.map((p, idx) => (
            <article key={`${p.nombre}-${idx}`} className="parl-item">
              <div className="parl-item-meta">
                {[p.tipo, p.especialidad, p.cobertura_snis].filter(Boolean).join(" · ") ||
                  "Prestación SNIS"}
              </div>
              <div className="parl-item-title">
                {p.nombre}
                {p.sinonimo ? ` (${p.sinonimo})` : ""}
              </div>
              <div className="parl-item-links">
                <button
                  type="button"
                  className="btn-text-accent"
                  onClick={() =>
                    onNavigate(
                      buildAssistantHref(
                        `Explicame en lenguaje claro si "${p.nombre}" está cubierto por el SNIS (PIAS / FNR) en Uruguay y qué requisitos tiene.`,
                        "salud",
                      ),
                    )
                  }
                >
                  Consultar cobertura →
                </button>
                {p.fnr_o_prestador ? (
                  <a
                    href={safeUrl(p.fnr_o_prestador)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="link-quiet-ext"
                  >
                    FNR ↗
                  </a>
                ) : null}
              </div>
            </article>
          ))
        )}
      </div>
      {ftm.length > 0 ? (
        <div style={{ marginTop: 14 }}>
          <h3 className="surface-title" style={{ fontSize: 14.5, margin: "0 0 8px" }}>
            Actualizaciones del Formulario Terapéutico (FTM)
          </h3>
          <div className="parl-list">
            {ftm.slice(0, 5).map((n, idx) => (
              <article key={`${n.titulo}-${idx}`} className="parl-item">
                <div className="parl-item-title">{n.titulo}</div>
                <div className="parl-item-links">
                  {n.url ? (
                    <button
                      type="button"
                      className="btn-outline-modern doc-mini-btn"
                      onClick={() =>
                        onOpenDoc({
                          url: n.url ?? "",
                          title: n.titulo,
                          kicker: "MSP · FTM",
                          scope: "salud",
                        })
                      }
                    >
                      Leer ordenanza acá
                    </button>
                  ) : null}
                  <button
                    type="button"
                    className="btn-text-accent"
                    onClick={() =>
                      onNavigate(
                        buildAssistantHref(
                          `Explicame en lenguaje claro qué cambia esta actualización del FTM del MSP: "${n.titulo}".`,
                          "salud",
                        ),
                      )
                    }
                  >
                    Explicar →
                  </button>
                  {n.url ? (
                    <a
                      href={safeUrl(n.url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="link-quiet-ext"
                    >
                      Original ↗
                    </a>
                  ) : null}
                </div>
              </article>
            ))}
          </div>
        </div>
      ) : null}
    </>
  );
}

export function SaludCoberturaPanel({
  onNavigate,
  onOpenDoc,
}: {
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const [q, setQ] = useState("");
  const [data, setData] = useState<SaludCoberturaResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const search = useCallback((nextQ: string): void => {
    setLoading(true);
    setError("");
    fetchServicios<SaludCoberturaResponse>({
      categoria: "cobertura_salud",
      q: nextQ || undefined,
      limit: 12,
    })
      .then(setData)
      .catch(() => setError("No se pudo consultar la cobertura de salud en este momento."))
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
        <h2 className="surface-title">Cobertura de salud (PIAS, FTM y FNR)</h2>
        <p className="surface-muted">
          Verificá si un estudio, procedimiento o prestación figura en el catálogo oficial del SNIS
          y seguí las actualizaciones del Formulario Terapéutico.
        </p>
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
          placeholder="Ej.: resonancia, ecografía, cesárea, hemodiálisis…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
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
        <SaludCoberturaBody data={data} q={q} onNavigate={onNavigate} onOpenDoc={onOpenDoc} />
      )}
    </div>
  );
}

export function EducacionPanel() {
  const [q, setQ] = useState("");
  const [sub, setSub] = useState("todos");
  const [depto, setDepto] = useState("");
  const [data, setData] = useState<AnepResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const search = useCallback((nextQ: string, nextSub: string, nextDepto: string): void => {
    setLoading(true);
    setError("");
    fetchServicios<AnepResponse>({
      categoria: "educacion",
      q: nextQ || undefined,
      subsistema: nextSub,
      departamento: nextDepto || undefined,
      limit: 15,
    })
      .then(setData)
      .catch(() => setError("No se pudieron cargar los centros ANEP en este momento."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        search("", "todos", "");
      }
    });
    return () => {
      active = false;
    };
  }, [search]);

  const totParts = Object.entries(data?.totales_por_subsistema ?? {}).map(
    ([k, v]) => `${k.toUpperCase()}: ${fmtInt(v)}`,
  );
  const centros = data?.centros ?? [];

  return (
    <div className="surface-card parl-panel">
      <div>
        <h2 className="surface-title">Centros educativos públicos (ANEP)</h2>
        <p className="surface-muted">
          Escuelas, liceos, UTU y centros de formación docente con dirección y teléfono oficial.
        </p>
      </div>
      <form
        className="inline-bar"
        onSubmit={(e) => {
          e.preventDefault();
          search(q.trim(), sub, depto.trim());
        }}
      >
        <input
          type="search"
          className="input-modern"
          placeholder="Ej.: Pocitos, Paso Molino, Escuela Técnica…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          className="input-modern"
          style={{ maxWidth: 170 }}
          value={sub}
          onChange={(e) => setSub(e.target.value)}
        >
          <option value="todos">Todos</option>
          <option value="dgeip">Primaria</option>
          <option value="dges">Liceos</option>
          <option value="dgetp">UTU</option>
          <option value="cfe">CFE</option>
        </select>
        <input
          type="text"
          className="input-modern"
          style={{ maxWidth: 165 }}
          placeholder="Departamento"
          value={depto}
          onChange={(e) => setDepto(e.target.value)}
        />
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
          {totParts.length > 0 ? (
            <p className="semana-meta" style={{ margin: "0 0 8px" }}>
              {totParts.join(" · ")}
            </p>
          ) : null}
          <div className="parl-list">
            {centros.length === 0 ? (
              <p className="surface-muted" style={{ margin: 0 }}>
                Sin centros encontrados con ese filtro.
              </p>
            ) : (
              centros.map((c, idx) => (
                <article key={`${c.nombre ?? idx}-${idx}`} className="parl-item">
                  <div className="parl-item-meta">
                    {[c.subsistema, c.departamento, c.localidad ?? c.barrio]
                      .filter(Boolean)
                      .join(" · ")}
                  </div>
                  <div className="parl-item-title">{c.nombre ?? "Centro educativo"}</div>
                  <div className="parl-item-meta">
                    {[c.direccion, c.telefono ? `Tel. ${c.telefono}` : "", c.correo]
                      .filter(Boolean)
                      .join(" · ")}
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
