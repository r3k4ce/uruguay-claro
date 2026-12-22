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
    <div className="mb-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {hasYears ? (
          <div className="flex flex-wrap gap-2" role="group" aria-label={ariaLabel}>
            <button
              type="button"
              onClick={() => onSelectYear(null)}
              className={`rounded-full border px-3 py-1 text-xs font-medium ${
                selectedYear === null
                  ? "border-cyan-700 bg-cyan-700 text-white"
                  : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {yearLabel(years)}
            </button>
            {years.map((yr) => (
              <button
                key={yr}
                type="button"
                onClick={() => onSelectYear(yr)}
                className={`rounded-full border px-3 py-1 text-xs font-medium ${
                  selectedYear === yr
                    ? "border-cyan-700 bg-cyan-700 text-white"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {yr}
              </button>
            ))}
          </div>
        ) : (
          <span />
        )}
        {hasFx ? (
          <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={showFx}
              onChange={(e) => onToggleFx(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-cyan-700"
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
    <div className="my-4">
      <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-600 uppercase">
        Evolución anual de adjudicaciones
      </h3>
      <DataTableRegion label="Evolución anual de adjudicaciones">
        <table className="w-full min-w-[520px] border-collapse text-left">
          <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2">Año</th>
              <th className="px-4 py-2 text-right">Adjud.</th>
              <th className="px-4 py-2">Montos por moneda</th>
              {showFx ? <th className="px-4 py-2 text-right">Equiv. UYU (BCU)</th> : null}
            </tr>
          </thead>
          <tbody>
            {rows.map((ev) => (
              <tr key={ev.anio} className="border-t border-slate-100">
                <td className="px-4 py-2 text-sm font-semibold text-slate-900">{ev.anio}</td>
                <td className="px-4 py-2 text-right text-sm text-slate-900 tabular-nums">
                  {fmtInt(ev.cantidad)}
                </td>
                <td className="px-4 py-2">
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(ev.totales_por_moneda).map(([cur, info]) => (
                      <Badge key={cur}>{fmtMoney(info.total, cur, true)}</Badge>
                    ))}
                  </div>
                </td>
                {showFx ? (
                  <td className="px-4 py-2 text-right text-sm text-slate-900 tabular-nums">
                    {fmtMoney(ev.total_uyu_bcu, "UYU", true)}
                  </td>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      </DataTableRegion>
    </div>
  );
}
