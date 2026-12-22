import { useEffect, useState } from "react";
import { fetchPresupuestoResumen, type BudgetGroupItem } from "../../api/legacy";
import { fmtUyuExact } from "../../lib/format";
import { buildAssistantHref } from "../../router";

const TAX_PRESETS = [5000, 10000, 15000, 30000] as const;

export function ImpuestosPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [amount, setAmount] = useState(10000);
  const [period, setPeriod] = useState<"mensual" | "anual">("mensual");
  const [areas, setAreas] = useState<BudgetGroupItem[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetchPresupuestoResumen(2026)
      .then((res) => {
        if (active) {
          setAreas(Array.isArray(res.areas) ? res.areas : []);
        }
      })
      .catch(() => {
        if (active) {
          setError("No se pudieron cargar los datos del Presupuesto 2026 en este momento.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const grandTotal = areas.reduce((acc, a) => acc + Number(a.monto_uyu || 0), 0) || 1;
  const maxAmt = Math.max(...areas.map((a) => Number(a.monto_uyu || 0)), 1);

  return (
    <div className="surface-card calc-panel">
      <div>
        <h2 className="surface-title">¿A dónde van tus impuestos?</h2>
        <p className="surface-muted">
          Estimá cuánto de lo que aportás se destina a cada área según el Presupuesto Nacional 2026.
        </p>
      </div>
      <div className="calc-form-grid">
        <label className="calc-field">
          <span className="calc-label">Aporte estimado en pesos uruguayos ($U)</span>
          <input
            type="number"
            className="input-modern"
            min="100"
            step="100"
            value={amount}
            onChange={(e) => setAmount(Math.max(0, Number(e.target.value)))}
          />
        </label>
        <div className="calc-field">
          <span className="calc-label">Período</span>
          <div className="seg-tabs" style={{ marginBottom: 0 }}>
            <button
              type="button"
              className={`seg-tab${period === "mensual" ? " is-active" : ""}`}
              onClick={() => setPeriod("mensual")}
            >
              Mensual
            </button>
            <button
              type="button"
              className={`seg-tab${period === "anual" ? " is-active" : ""}`}
              onClick={() => setPeriod("anual")}
            >
              Anual
            </button>
          </div>
        </div>
      </div>
      <div className="calc-presets">
        {TAX_PRESETS.map((val) => (
          <button
            key={val}
            type="button"
            className={`calc-preset-btn${amount === val ? " is-active" : ""}`}
            onClick={() => setAmount(val)}
          >
            {fmtUyuExact(val)}
          </button>
        ))}
      </div>
      <div className="calc-summary-banner">
        <span className="calc-summary-kicker">Distribución proporcional 2026</span>
        <span className="calc-summary-value">
          {fmtUyuExact(amount)} / {period === "anual" ? "año" : "mes"}
        </span>
        <span className="calc-summary-sub">
          Calculado sobre las 20 áreas programáticas del gasto nacional presupuestado.
        </span>
      </div>
      <div className="bars-stack">
        {error ? (
          <p className="surface-muted">{error}</p>
        ) : areas.length === 0 ? (
          <div className="skeleton skeleton-card" />
        ) : (
          areas.map((a) => {
            const share = Number(a.monto_uyu || 0) / grandTotal;
            const myUyu = amount * share;
            const pctLabel = (share * 100).toLocaleString("es-UY", {
              minimumFractionDigits: 1,
              maximumFractionDigits: 1,
            });
            const barPct = Math.max(2, (Number(a.monto_uyu || 0) / maxAmt) * 100);
            return (
              <div key={a.grupo} className="inline-chart-row">
                <div className="inline-chart-meta">
                  <span className="inline-chart-label">{a.grupo}</span>
                  <span className="inline-chart-value">
                    {fmtUyuExact(myUyu)}{" "}
                    <span style={{ fontWeight: 400, color: "var(--ink-muted)" }}>
                      ({pctLabel}%)
                    </span>
                  </span>
                </div>
                <div className="inline-chart-track" aria-hidden="true">
                  <div className="inline-chart-fill" style={{ width: `${barPct.toFixed(1)}%` }} />
                </div>
              </div>
            );
          })
        )}
      </div>
      <div className="calc-footer-row">
        <p className="calc-note">
          Distribución orientativa basada en el peso de cada área en el Presupuesto Nacional 2026.
        </p>
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                "Explicame en lenguaje claro cómo se distribuye el Presupuesto Nacional 2026 y qué porcentaje va a educación y salud.",
                "presupuesto",
              ),
            )
          }
        >
          Analizar el presupuesto 2026 →
        </button>
      </div>
    </div>
  );
}
