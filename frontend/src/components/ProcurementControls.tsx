import type { AnnualEvolutionItem, BcuEquivalenteInfo } from "../api/types";
import { fmtInt, fmtMoney } from "../lib/format";
import { Badge, DataTableRegion, Notice } from "./ui";

function yearLabel(years: number[]): string {
  const newest = years[0];
  const oldest = years[years.length - 1];
  if (years.length > 1 && newest !== undefined && oldest !== undefined) {
    return `Todos (${oldest}–${newest})`;
  }
  return "Todos";
}

export function ProcurementControls({
  years,
  selectedYear,
  onSelectYear,
  fxInfo,
  showFx,
  onToggleFx,
  ariaLabel,
}: {
  years: number[];
  selectedYear: number | null;
  onSelectYear: (year: number | null) => void;
  fxInfo?: BcuEquivalenteInfo;
  showFx: boolean;
  onToggleFx: (next: boolean) => void;
  ariaLabel: string;
}) {
  const hasYears = years.length > 1;
  const hasFx = Boolean(fxInfo?.disponible);
  if (!hasYears && !hasFx) {
    return null;
  }
  return (
    <div className="uc-inline-stack" style={{ marginBottom: 14 }}>
      <div className="hub-section-head" style={{ marginBottom: 0 }}>
        {hasYears ? (
          <div className="hub-inline-links" role="group" aria-label={ariaLabel}>
            <button
              type="button"
              onClick={() => onSelectYear(null)}
              className={`hub-chip${selectedYear === null ? " is-active" : ""}`}
            >
              {yearLabel(years)}
            </button>
            {years.map((yr) => (
              <button
                key={yr}
                type="button"
                onClick={() => onSelectYear(yr)}
                className={`hub-chip${selectedYear === yr ? " is-active" : ""}`}
              >
                {yr}
              </button>
            ))}
          </div>
        ) : (
          <span />
        )}
        {hasFx ? (
          <label className="hub-fx-toggle">
            <input
              type="checkbox"
              checked={showFx}
              onChange={(e) => onToggleFx(e.target.checked)}
            />
            Ver equivalente en UYU (cotización oficial BCU)
          </label>
        ) : null}
      </div>
      {showFx && fxInfo?.disponible ? (
        <Notice tone="info">
          <strong>Equivalente referencial en UYU (BCU):</strong>{" "}
          {fmtMoney(fxInfo.total_uyu_bcu, "UYU", false)} ({fxInfo.cobertura_pct}% convertidas a
          cotización oficial BCU del día o último hábil previo; excluye anomalías).
        </Notice>
      ) : null}
    </div>
  );
}

export function AnnualEvolutionTable({
  rows,
  showFx,
}: {
  rows?: AnnualEvolutionItem[];
  showFx: boolean;
}) {
  if (!rows || rows.length <= 1) {
    return null;
  }
  return (
    <div style={{ margin: "14px 0" }}>
      <h3 className="hub-kpi-label" style={{ marginBottom: 6 }}>
        Evolución anual de adjudicaciones
      </h3>
      <DataTableRegion label="Evolución anual de adjudicaciones">
        <table className="hub-table">
          <thead>
            <tr>
              <th>Año</th>
              <th className="hub-num">Adjud.</th>
              <th>Montos por moneda</th>
              {showFx ? <th className="hub-num">Equiv. UYU (BCU)</th> : null}
            </tr>
          </thead>
          <tbody>
            {rows.map((ev) => (
              <tr key={ev.anio}>
                <td>
                  <strong>{ev.anio}</strong>
                </td>
                <td className="hub-num">{fmtInt(ev.cantidad)}</td>
                <td>
                  <div className="hub-inline-links">
                    {Object.entries(ev.totales_por_moneda).map(([cur, info]) => (
                      <Badge key={cur}>{fmtMoney(info.total, cur, true)}</Badge>
                    ))}
                  </div>
                </td>
                {showFx ? (
                  <td className="hub-num">{fmtMoney(ev.total_uyu_bcu, "UYU", true)}</td>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      </DataTableRegion>
    </div>
  );
}
