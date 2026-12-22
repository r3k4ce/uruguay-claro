import { useMemo, useState } from "react";
import { fmtUyuExact } from "../../lib/format";
import { buildAssistantHref } from "../../router";
import { computeBusinessDays, computeLaborEstimate, dateKey } from "./bizDays";

const BIZ_PRESETS: ReadonlyArray<{ days: number; label: string }> = [
  { days: 5, label: "5 días · Habeas data" },
  { days: 10, label: "10 días · Reclamo" },
  { days: 20, label: "20 días · Información pública" },
  { days: 40, label: "40 días · Con prórroga" },
];

function formatPlazosMeta(result: ReturnType<typeof computeBusinessDays>): string {
  if (!result) {
    return "Elegí una fecha y cantidad de días.";
  }
  const parts = [`Transcurren ${result.calDays} días corridos`];
  if (result.skippedCount > 0) {
    parts.push(
      `${result.skippedCount} feriado${result.skippedCount === 1 ? "" : "s"} descontado${result.skippedCount === 1 ? "" : "s"}`,
    );
  }
  if (result.feriaDays > 0) {
    parts.push(`${result.feriaDays} día${result.feriaDays === 1 ? "" : "s"} de feria judicial`);
  }
  if (result.skippedCount === 0 && result.feriaDays === 0) {
    parts.push("Sin feriados en el medio");
  }
  return `${parts.join(" · ")}.`;
}

export function PlazosPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [bizType, setBizType] = useState<"administrativo" | "judicial">("administrativo");
  const [startDate, setStartDate] = useState(() => dateKey(new Date()));
  const [days, setDays] = useState(20);

  const result = useMemo(
    () => computeBusinessDays(startDate, days, bizType),
    [bizType, days, startDate],
  );
  const pills = result?.pills ?? [];

  return (
    <div className="surface-card calc-panel">
      <div>
        <h2 className="surface-title">Contador de días hábiles</h2>
        <p className="surface-muted">
          Calculá vencimientos reales excluyendo fines de semana, Carnaval, Semana de Turismo,
          feriados nacionales y ferias judiciales.
        </p>
      </div>
      <div className="seg-tabs" style={{ marginBottom: 0 }} role="tablist" aria-label="Tipo de plazo">
        <button
          type="button"
          className={`seg-tab${bizType === "administrativo" ? " is-active" : ""}`}
          onClick={() => setBizType("administrativo")}
        >
          Administrativo
        </button>
        <button
          type="button"
          className={`seg-tab${bizType === "judicial" ? " is-active" : ""}`}
          onClick={() => setBizType("judicial")}
        >
          Judicial (con ferias)
        </button>
      </div>
      <div className="calc-form-grid">
        <label className="calc-field">
          <span className="calc-label">Fecha de presentación</span>
          <input
            type="date"
            className="input-modern"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
        </label>
        <label className="calc-field">
          <span className="calc-label">Cantidad de días hábiles</span>
          <input
            type="number"
            className="input-modern"
            min="1"
            max="180"
            value={days}
            onChange={(e) => setDays(Math.max(1, Math.min(180, Number(e.target.value))))}
          />
        </label>
      </div>
      <div className="calc-presets">
        {BIZ_PRESETS.map((p) => (
          <button
            key={p.days}
            type="button"
            className={`calc-preset-btn${days === p.days ? " is-active" : ""}`}
            onClick={() => setDays(p.days)}
          >
            {p.label}
          </button>
        ))}
      </div>
      <div className="calc-summary-banner">
        <span className="calc-summary-kicker">
          {result
            ? `Vencimiento estimado (${days} días hábiles · ${result.modeLabel})`
            : "Fecha de vencimiento estimada"}
        </span>
        <span className="calc-summary-value">{result?.formattedDate ?? "—"}</span>
        <span className="calc-summary-sub">{formatPlazosMeta(result)}</span>
        {pills.length > 0 ? (
          <div className="calc-holidays-row">
            {pills.map((pill) => (
              <span key={pill} className="calc-holiday-pill">
                {pill}
              </span>
            ))}
          </div>
        ) : null}
      </div>
      <div className="calc-footer-row">
        <p className="calc-note">
          Incluye feriados nacionales fijos, Carnaval, Semana de Turismo y (en modo judicial) las
          ferias del 25/12 al 31/1 y del 1/7 al 15/7.
        </p>
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                "¿Qué pasa en Uruguay si vence un pedido de acceso a la información pública sin respuesta?",
                "leyes",
              ),
            )
          }
        >
          ¿Qué pasa si vence sin respuesta? →
        </button>
      </div>
    </div>
  );
}

export function LaboralPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [salary, setSalary] = useState(45000);
  const [years, setYears] = useState(3);
  const [months, setMonths] = useState(6);

  const est = useMemo(
    () => computeLaborEstimate(salary, years, months),
    [months, salary, years],
  );

  return (
    <div className="surface-card calc-panel">
      <div>
        <h2 className="surface-title">Estimador laboral orientativo</h2>
        <p className="surface-muted">
          Referencia rápida de aguinaldo, licencia anual, salario vacacional y despido común en la
          actividad privada.
        </p>
      </div>
      <div className="calc-form-grid">
        <label className="calc-field">
          <span className="calc-label">Sueldo mensual nominal ($U)</span>
          <input
            type="number"
            className="input-modern"
            min="0"
            step="500"
            value={salary}
            onChange={(e) => setSalary(Math.max(0, Number(e.target.value)))}
          />
        </label>
        <label className="calc-field">
          <span className="calc-label">Años trabajados</span>
          <input
            type="number"
            className="input-modern"
            min="0"
            max="50"
            step="0.5"
            value={years}
            onChange={(e) => setYears(Math.max(0, Math.min(50, Number(e.target.value))))}
          />
        </label>
        <label className="calc-field">
          <span className="calc-label">Meses en el semestre (1–6)</span>
          <input
            type="number"
            className="input-modern"
            min="1"
            max="6"
            value={months}
            onChange={(e) => setMonths(Math.max(1, Math.min(6, Number(e.target.value))))}
          />
        </label>
      </div>
      <div className="calc-result-grid">
        <div className="calc-kpi">
          <span className="calc-kpi-label">Aguinaldo del semestre (Ley 12.840)</span>
          <span className="calc-kpi-val">{fmtUyuExact(est.aguinaldo)}</span>
          <span className="calc-kpi-sub">
            Calculado sobre {months} mes{months === 1 ? "" : "es"} de sueldo nominal (sin descontar
            aportes).
          </span>
        </div>
        <div className="calc-kpi">
          <span className="calc-kpi-label">
            Licencia y salario vacacional (Leyes 12.590 y 16.101)
          </span>
          <span className="calc-kpi-val">{est.diasLicencia} días</span>
          <span className="calc-kpi-sub">
            Salario vacacional estimado: <strong>{fmtUyuExact(est.salarioVacacional)}</strong>{" "}
            (aprox. 80% del jornal × {est.diasLicencia} días).
          </span>
        </div>
        <div className="calc-kpi">
          <span className="calc-kpi-label">Despido común estimado (Leyes 10.489 y 10.570)</span>
          <span className="calc-kpi-val">{fmtUyuExact(est.despidoBase)}</span>
          <span className="calc-kpi-sub">
            {est.despidoMensualidades} mensualidad{est.despidoMensualidades === 1 ? "" : "es"} base
            · Con incidencias aprox.: <strong>{fmtUyuExact(est.despidoConInc)}</strong>.
          </span>
        </div>
      </div>
      <div className="calc-footer-row">
        <p className="calc-note">
          Cálculo orientativo según normas generales de la actividad privada. Para casos especiales
          consultá en el asistente o el MTSS.
        </p>
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                "Explicame mis derechos laborales en Uruguay sobre aguinaldo, licencia, salario vacacional y despido.",
                "leyes",
              ),
            )
          }
        >
          Consultar mis derechos laborales →
        </button>
      </div>
    </div>
  );
}
