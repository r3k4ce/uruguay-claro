import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  fetchPresupuestoResumen,
  searchPresupuesto,
  type BudgetGroupItem,
  type PresupuestoBuscarResponse,
  type PresupuestoResumenResponse,
} from "../api/legacy";
import { fmtInt, fmtUyuShort } from "../lib/format";
import { buildAssistantHref } from "../router";

const YEARS = [2026, 2027, 2028, 2029] as const;

function BarsList({
  items,
  onPick,
}: {
  items: BudgetGroupItem[];
  onPick?: (grupo: string) => void;
}) {
  if (items.length === 0) {
    return <p className="surface-muted">Sin datos.</p>;
  }
  const max = Math.max(...items.map((x) => Number(x.monto_uyu || 0)), 1);
  return (
    <div className="bars-stack">
      {items.slice(0, 8).map((item) => {
        const pct = Math.max(2, (Number(item.monto_uyu || 0) / max) * 100);
        const content = (
          <>
            <div className="bar-meta">
              <span className="bar-name">{item.grupo}</span>
              <span className="bar-amount">
                {fmtUyuShort(item.monto_uyu)} · {item.porcentaje_total}%
              </span>
            </div>
            <div className="bar-track">
              <div className="bar-fill" style={{ width: `${pct.toFixed(1)}%` }} />
            </div>
          </>
        );
        return onPick ? (
          <div
            key={item.grupo}
            className="bar-row"
            role="button"
            tabIndex={0}
            onClick={() => onPick(item.grupo)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onPick(item.grupo);
              }
            }}
          >
            {content}
          </div>
        ) : (
          <div key={item.grupo} className="bar-row">
            {content}
          </div>
        );
      })}
    </div>
  );
}

function SearchResultsArea({
  data,
  query,
  loading,
  error,
  onNavigate,
}: {
  data: PresupuestoBuscarResponse | null;
  query: string;
  loading: boolean;
  error: string;
  onNavigate: (to: string) => void;
}) {
  if (loading) {
    return <div className="skeleton skeleton-card" />;
  }
  if (error) {
    return <p className="surface-muted">{error}</p>;
  }
  if (!data) {
    return null;
  }
  const items = data.gastos.items;
  const puestos = data.puestos.items;
  if (items.length === 0 && puestos.length === 0) {
    return <p className="surface-muted">Sin resultados para &quot;{query}&quot;.</p>;
  }
  return (
    <>
      {items.length > 0 ? (
        <>
          <h3 className="surface-title" style={{ marginBottom: 8 }}>
            Programas ({data.anio}) — {fmtUyuShort(data.gastos.total_filtrado_uyu)}
          </h3>
          <div className="table-scroll">
            <table className="result-table">
              <thead>
                <tr>
                  <th>Programa</th>
                  <th style={{ textAlign: "right" }}>Monto</th>
                  <th style={{ textAlign: "right" }}>%</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((it) => (
                  <tr key={it.grupo}>
                    <td>{it.grupo}</td>
                    <td style={{ textAlign: "right" }}>{fmtUyuShort(it.monto_uyu)}</td>
                    <td style={{ textAlign: "right" }}>{it.porcentaje_total}%</td>
                    <td style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        className="btn-text-accent"
                        onClick={() =>
                          onNavigate(
                            buildAssistantHref(
                              `Explicame qué incluye el programa presupuestal "${it.grupo}" en ${data.anio} y su evolución 2026–2029.`,
                              "presupuesto",
                            ),
                          )
                        }
                      >
                        Explicar
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
      {puestos.length > 0 ? (
        <>
          <h3 className="surface-title" style={{ margin: "14px 0 8px" }}>
            Puestos 2025 — {fmtInt(data.puestos.resumen.ocupados)} ocupados,{" "}
            {fmtInt(data.puestos.resumen.vacantes)} vacantes
          </h3>
          <div className="table-scroll">
            <table className="result-table">
              <thead>
                <tr>
                  <th>Institución</th>
                  <th style={{ textAlign: "right" }}>Ocup.</th>
                  <th style={{ textAlign: "right" }}>Vac.</th>
                  <th style={{ textAlign: "right" }}>Mensual</th>
                </tr>
              </thead>
              <tbody>
                {puestos.slice(0, 8).map((p) => (
                  <tr key={p.grupo}>
                    <td>{p.grupo}</td>
                    <td style={{ textAlign: "right" }}>{fmtInt(p.ocupados)}</td>
                    <td style={{ textAlign: "right" }}>{fmtInt(p.vacantes)}</td>
                    <td style={{ textAlign: "right" }}>{fmtUyuShort(p.importe_mensual_uyu)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </>
  );
}

function sumAreasByKeyword(summary: PresupuestoResumenResponse | null, kw: string): number {
  const hit = summary?.areas.find((a) => a.grupo.toUpperCase().includes(kw));
  return Number(hit?.monto_uyu ?? 0);
}

function computeBudgetMetrics(summary: PresupuestoResumenResponse | null, year: number) {
  const totals = summary?.totales_gastos;
  const totalYr = Number(totals?.[String(year)] ?? 0);
  const eduSalSum = sumAreasByKeyword(summary, "EDUCAC") + sumAreasByKeyword(summary, "SALUD");
  const eduSalPct = totalYr ? `${((eduSalSum / totalYr) * 100).toFixed(1)}%` : "—";
  return { totalYr, eduSalSum, eduSalPct };
}

function BudgetKpisRow({
  year,
  summary,
}: {
  year: number;
  summary: PresupuestoResumenResponse | null;
}) {
  const { totalYr, eduSalSum, eduSalPct } = computeBudgetMetrics(summary, year);
  return (
    <div className="metrics-row">
      <div className="metric-tile">
        <span className="metric-lbl">Gasto total {year}</span>
        <span className="metric-val">{totalYr ? fmtUyuShort(totalYr) : "—"}</span>
        <span className="metric-sub">Ley N° 20.446</span>
      </div>
      <div className="metric-tile">
        <span className="metric-lbl">Educación + Salud</span>
        <span className="metric-val">{eduSalPct}</span>
        <span className="metric-sub">{eduSalSum ? fmtUyuShort(eduSalSum) : "Del gasto total"}</span>
      </div>
      <div className="metric-tile">
        <span className="metric-lbl">Ingresos proyectados</span>
        <span className="metric-val">
          {summary ? fmtUyuShort(summary.total_recursos_anio) : "—"}
        </span>
        <span className="metric-sub">Tributarios y otros</span>
      </div>
      <div className="metric-tile">
        <span className="metric-lbl">Puestos 2025</span>
        <span className="metric-val">
          {summary ? fmtInt(summary.puestos_resumen.total_puestos) : "—"}
        </span>
        <span className="metric-sub">
          {summary ? `${fmtInt(summary.puestos_resumen.ocupados)} ocupados` : "Ocupados y vacantes"}
        </span>
      </div>
    </div>
  );
}

function EvolutionStrip({
  year,
  summary,
  onSelectYear,
}: {
  year: number;
  summary: PresupuestoResumenResponse | null;
  onSelectYear: (yr: number) => void;
}) {
  const base2026 = Number(summary?.totales_gastos["2026"] ?? 0);
  return (
    <div className="surface-card evolution-card" aria-label="Evolución plurianual 2026-2029">
      <div className="surface-top-row">
        <span className="surface-label">Evolución 2026–2029</span>
        <span className="surface-muted desktop-only-inline">Variación frente a 2026</span>
      </div>
      <div className="evolution-strip">
        {YEARS.map((yr) => {
          const val = Number(summary?.totales_gastos[String(yr)] ?? 0);
          const deltaPct = base2026 && yr !== 2026 ? ((val - base2026) / base2026) * 100 : 0;
          const deltaTxt =
            yr === 2026
              ? "Año base"
              : `${deltaPct >= 0 ? "+" : ""}${deltaPct.toFixed(2).replace(".", ",")}% vs. 2026`;
          return (
            <button
              key={yr}
              type="button"
              className={`evo-col${yr === year ? " is-active" : ""}`}
              onClick={() => onSelectYear(yr)}
            >
              <div className="evo-year">{yr}</div>
              <div className="evo-val">{val ? fmtUyuShort(val) : "—"}</div>
              <div className="evo-delta">{deltaTxt}</div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

function BudgetChartsGrid({
  year,
  summary,
  onPick,
  onNavigate,
}: {
  year: number;
  summary: PresupuestoResumenResponse | null;
  onPick: (grupo: string) => void;
  onNavigate: (to: string) => void;
}) {
  return (
    <div className="charts-grid">
      <div className="surface-card chart-panel">
        <div className="surface-top-row">
          <h2 className="surface-title">Áreas programáticas</h2>
          <button
            type="button"
            className="btn-text-accent"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Analizá la distribución del Presupuesto ${year} por áreas programáticas.`,
                  "presupuesto",
                ),
              )
            }
          >
            Analizar →
          </button>
        </div>
        <p className="chart-hint">Tocá una barra para filtrar programas abajo.</p>
        <BarsList items={(summary?.areas ?? []).slice(0, 12)} onPick={onPick} />
      </div>

      <div className="surface-card chart-panel">
        <div className="surface-top-row">
          <h2 className="surface-title">Instituciones principales</h2>
          <button
            type="button"
            className="btn-text-accent"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Analizá los organismos con mayor presupuesto en ${year}.`,
                  "presupuesto",
                ),
              )
            }
          >
            Analizar →
          </button>
        </div>
        <p className="chart-hint">Tocá una barra para filtrar programas abajo.</p>
        <BarsList items={summary?.instituciones ?? []} onPick={onPick} />
      </div>

      <div className="surface-card chart-panel">
        <div className="surface-top-row">
          <h2 className="surface-title">Gasto por tipo</h2>
        </div>
        <BarsList items={summary?.tipos_gasto ?? []} />
      </div>

      <div className="surface-card chart-panel">
        <div className="surface-top-row">
          <h2 className="surface-title">Origen de los ingresos</h2>
        </div>
        <BarsList items={summary?.recursos_clases ?? []} />
      </div>
    </div>
  );
}

export function PresupuestoPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [year, setYear] = useState<number>(2026);
  const [summary, setSummary] = useState<PresupuestoResumenResponse | null>(null);
  const [query, setQuery] = useState("");
  const [searchData, setSearchData] = useState<PresupuestoBuscarResponse | null>(null);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState("");

  useEffect(() => {
    let active = true;
    fetchPresupuestoResumen(year)
      .then((res) => {
        if (active) {
          setSummary(res);
        }
      })
      .catch(() => {
        if (active) {
          setSummary(null);
        }
      });
    return () => {
      active = false;
    };
  }, [year]);

  const runSearch = useCallback(
    (q: string): void => {
      setQuery(q);
      setSearchLoading(true);
      setSearchError("");
      searchPresupuesto(q, year)
        .then(setSearchData)
        .catch(() => setSearchError("Error al consultar el presupuesto."))
        .finally(() => setSearchLoading(false));
    },
    [year],
  );

  function handleSearchSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    runSearch(query.trim());
  }

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Presupuesto 2025–2029</h1>
          <p className="explorer-subtitle">
            Cifras oficiales de la Ley N° 20.446 en pesos uruguayos nominales.
          </p>
        </div>
        <div className="year-segmented" role="group" aria-label="Año presupuestal">
          {YEARS.map((yr) => (
            <button
              key={yr}
              type="button"
              className={`year-seg${year === yr ? " is-active" : ""}`}
              onClick={() => setYear(yr)}
            >
              {yr}
            </button>
          ))}
        </div>
      </header>

      <BudgetKpisRow year={year} summary={summary} />
      <EvolutionStrip year={year} summary={summary} onSelectYear={setYear} />
      <BudgetChartsGrid year={year} summary={summary} onPick={runSearch} onNavigate={onNavigate} />

      <div className="surface-card search-panel">
        <div className="surface-top-row">
          <div>
            <h2 className="surface-title">Buscar programas y puestos</h2>
            <p className="surface-muted">Partidas por organismo, hospital o cargo.</p>
          </div>
          <a
            href="https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029"
            target="_blank"
            rel="noopener noreferrer"
            className="btn-outline-modern"
          >
            Fuente oficial ↗
          </a>
        </div>
        <form className="inline-bar" onSubmit={handleSearchSubmit}>
          <input
            type="search"
            className="input-modern"
            placeholder="Ej.: ASSE, Vivienda, ANEP, Docente…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="submit" className="btn-primary-modern">
            Buscar
          </button>
        </form>
        <div className="search-results-area">
          <SearchResultsArea
            data={searchData}
            query={query}
            loading={searchLoading}
            error={searchError}
            onNavigate={onNavigate}
          />
        </div>
      </div>
    </>
  );
}
