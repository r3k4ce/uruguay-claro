import { useCallback, useEffect, useState } from "react";
import { fetchFreshness, type FreshnessResponse } from "../api/legacy";
import { showToast } from "../lib/assistantStorage";
import { fmtInt } from "../lib/format";
import { buildAssistantHref } from "../router";

const LIVE_ROUTE_RULES: ReadonlyArray<{ tokens: ReadonlyArray<string>; path: string }> = [
  {
    tokens: [
      "tarifas ute",
      "sucive",
      "rupe",
      "cobertura de salud",
      "centros educativos",
      "seguridad",
      "inumet",
    ],
    path: "/servicios",
  },
  { tokens: ["banco central", "bcu", "bps", "combustibles", "ine y mef"], path: "/calculadoras" },
  { tokens: ["diario oficial", "digesto"], path: "/digesto" },
  { tokens: ["consejos de salarios", "mtss"], path: "/salarios" },
  { tokens: ["tribunal de cuentas", "uaip"], path: "/control" },
  { tokens: ["defensa del consumidor", "sipc"], path: "/consumidor" },
  { tokens: ["empleo público", "uruguay concursa"], path: "/semana" },
  { tokens: ["jurisprudencia", "poder judicial"], path: "/jurisprudencia" },
  { tokens: ["parlamento"], path: "/parlamento" },
  { tokens: ["jutep"], path: "/jutep" },
];

function mapLiveSourceRoute(nombre: string): string | null {
  const lower = nombre.toLowerCase();
  const match = LIVE_ROUTE_RULES.find((rule) => rule.tokens.some((tok) => lower.includes(tok)));
  return match ? match.path : null;
}

function fmtFechaUy(isoStr?: string): string {
  if (!isoStr) {
    return "Pendiente";
  }
  const dt = new Date(isoStr);
  if (Number.isNaN(dt.getTime())) {
    return isoStr;
  }
  return dt.toLocaleString("es-UY", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function buildSummaryBanner(data: FreshnessResponse | null, error: boolean) {
  if (error) {
    return {
      kicker: "Estado de fuentes",
      value: "—",
      sub: "No se pudo verificar el estado en este momento.",
    };
  }
  if (!data) {
    return {
      kicker: "Actualización automática",
      value: "Verificando estado…",
      sub: "Consultando fuentes oficiales.",
    };
  }
  const auto = data.auto_sync;
  const chkTxt = auto?.ultimo_chequeo
    ? `Último chequeo: ${fmtFechaUy(auto.ultimo_chequeo)}`
    : "Chequeo automático habilitado";
  const intTxt = auto?.intervalo_chequeo_min ? ` · Cada ${auto.intervalo_chequeo_min} min` : "";
  const cTxt = data.compras_fecha_max ? ` · Compras estatales hasta ${data.compras_fecha_max}` : "";
  return {
    kicker: "Actualización automática",
    value: auto?.enabled ? "Activa y funcionando" : "Modo manual",
    sub: `${chkTxt}${intTxt}${cTxt}`,
  };
}

function LiveSourcesGrid({
  data,
  error,
  onNavigate,
}: {
  data: FreshnessResponse | null;
  error: boolean;
  onNavigate: (to: string) => void;
}) {
  if (!data && !error) {
    return <div className="skeleton skeleton-card" />;
  }
  if (error && !data) {
    return (
      <p className="surface-muted" style={{ margin: 0 }}>
        Sin respuesta en este momento. Probá actualizar en unos segundos.
      </p>
    );
  }
  return (
    <>
      {(data?.en_vivo ?? []).map((src, idx) => {
        const target = mapLiveSourceRoute(src.fuente);
        return (
          <article key={`${src.fuente}-${idx}`} className="fuente-card">
            <div className="fuente-card-head">
              <h3 className="fuente-card-title">{src.fuente}</h3>
              <span className="status-pill-ok">
                <span className="live-dot" aria-hidden="true" />
                En vivo
              </span>
            </div>
            {target ? (
              <div>
                <button
                  type="button"
                  className="btn-text-accent"
                  onClick={() => onNavigate(target)}
                >
                  Abrir sección →
                </button>
              </div>
            ) : null}
          </article>
        );
      })}
    </>
  );
}

function SyncSourcesGrid({
  data,
  error,
}: {
  data: FreshnessResponse | null;
  error: boolean;
}) {
  if (!data && !error) {
    return <div className="skeleton skeleton-card" />;
  }
  if (error && !data) {
    return (
      <p className="surface-muted" style={{ margin: 0 }}>
        Sin respuesta en este momento. Probá actualizar en unos segundos.
      </p>
    );
  }
  return (
    <>
      {(data?.sincronizadas ?? []).map((src, idx) => {
        const isOk = src.estado === "ok" || src.estado === "seeded";
        const isPend = src.estado === "pendiente";
        const pillCls = isOk ? "status-pill-ok" : "status-pill-warn";
        const pillLbl = isOk ? "Al día" : isPend ? "Pendiente" : "En revisión";
        return (
          <article key={`${src.fuente}-${idx}`} className="fuente-card">
            <div className="fuente-card-head">
              <h3 className="fuente-card-title">{src.fuente}</h3>
              <span className={pillCls}>{pillLbl}</span>
            </div>
            <div className="fuente-card-meta">
              <div>
                <strong>{fmtInt(src.registros ?? 0)}</strong> registros · Frecuencia:{" "}
                {src.cadencia ?? "Periódica"}
              </div>
              <div>Actualizada: {fmtFechaUy(src.ultima_actualizacion)}</div>
            </div>
          </article>
        );
      })}
    </>
  );
}

export function FuentesPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [data, setData] = useState<FreshnessResponse | null>(null);
  const [error, setError] = useState(false);

  const load = useCallback((notify: boolean): void => {
    setError(false);
    fetchFreshness()
      .then((res) => {
        setData(res);
        if (notify) {
          showToast("Estado de fuentes actualizado");
        }
      })
      .catch(() => setError(true));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        load(false);
      }
    });
    return () => {
      active = false;
    };
  }, [load]);

  const summary = buildSummaryBanner(data, error);
  const liveCount = data ? (data.en_vivo ?? []).length : 18;
  const syncCount = data ? (data.sincronizadas ?? []).length : 8;

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Fuentes al día</h1>
          <p className="explorer-subtitle">
            Estado real de cada fuente oficial consultada en vivo o actualizada automáticamente en
            Uruguay Claro.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn-outline-modern"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  "¿Qué fuentes oficiales de Uruguay incluye esta app y cada cuánto se actualizan?",
                  "all",
                ),
              )
            }
          >
            ¿Qué información incluye? →
          </button>
          <button type="button" className="btn-outline-modern" onClick={() => load(true)}>
            Actualizar
          </button>
        </div>
      </header>

      <div className="calc-summary-banner">
        <span className="calc-summary-kicker">{summary.kicker}</span>
        <span className="calc-summary-value">{summary.value}</span>
        <span className="calc-summary-sub">{summary.sub}</span>
      </div>

      <div className="surface-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="surface-top-row">
          <h2 className="surface-title">Fuentes consultadas en vivo ({liveCount})</h2>
          <span className="status-pill-ok">
            <span className="live-dot" aria-hidden="true" /> Tiempo real
          </span>
        </div>
        <div className="fuentes-grid">
          <LiveSourcesGrid data={data} error={error} onNavigate={onNavigate} />
        </div>
      </div>

      <div className="surface-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="surface-top-row">
          <h2 className="surface-title">Fuentes actualizadas automáticamente ({syncCount})</h2>
          <span className="mono-pill">Sin intervención manual</span>
        </div>
        <div className="fuentes-grid">
          <SyncSourcesGrid data={data} error={error} />
        </div>
      </div>
    </>
  );
}
