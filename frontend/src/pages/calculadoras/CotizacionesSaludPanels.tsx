import { useEffect, useState } from "react";
import {
  fetchEconomia,
  fetchParametros,
  fetchSaludPrestadores,
  type EconomiaResponse,
  type ParametrosResponse,
  type SaludPrestador,
} from "../../api/legacy";
import { fmtInt, fmtUyuExact } from "../../lib/format";
import { buildAssistantHref } from "../../router";

const BCU_PRESETS = [
  { amount: 10, unit: "UR", label: "10 UR" },
  { amount: 100, unit: "UI", label: "100 UI" },
  { amount: 1000, unit: "UI", label: "1.000 UI" },
  { amount: 100, unit: "USD", label: "100 USD" },
] as const;

function formatFromUyu(
  byIso: Map<string, { valor_uyu: number }>,
  amount: number,
  cierre: string,
): { value: string; sub: string } {
  const specs: ReadonlyArray<[string, string, string]> = [
    ["UI", "", " UI"],
    ["UR", "", " UR"],
    ["USD", "US$ ", ""],
  ];
  const parts = specs
    .map(([iso, pre, suf]) => {
      const rate = Number(byIso.get(iso)?.valor_uyu ?? 0);
      return rate ? `${pre}${(amount / rate).toFixed(2).replace(".", ",")}${suf}` : "";
    })
    .filter(Boolean);
  return { value: parts.join(" · ") || "—", sub: `BCU (${cierre})` };
}

function formatToUyu(
  entry: { nombre: string; valor_uyu: number } | undefined,
  amount: number,
  unit: string,
): { value: string; sub: string } {
  const rate = Number(entry?.valor_uyu ?? 0);
  const uyu = (amount * rate).toLocaleString("es-UY", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const rateFmt = rate.toLocaleString("es-UY", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  });
  return { value: `$U ${uyu}`, sub: `${entry?.nombre ?? unit} = $U ${rateFmt}` };
}

function computeConversionSummary(
  eco: EconomiaResponse | null,
  amount: number,
  unit: string,
  loaded: boolean,
): { value: string; sub: string } {
  const bcu = eco?.bcu;
  const rates = bcu?.cotizaciones ?? [];
  if (rates.length === 0) {
    return {
      value: "—",
      sub: loaded
        ? "Cotizaciones del Banco Central del Uruguay no disponibles en este momento."
        : "Cargando cotizaciones del Banco Central del Uruguay…",
    };
  }
  const byIso = new Map(rates.map((r) => [r.iso, r]));
  return unit === "UYU"
    ? formatFromUyu(byIso, amount, bcu?.fecha_cierre ?? "")
    : formatToUyu(byIso.get(unit), amount, unit);
}

function BpsParamsGrid({ params }: { params: ParametrosResponse | null }) {
  const bpsVals = params?.bps?.valores;
  const fuels = (params?.combustibles?.ursea_ppi_consumidor ?? []).slice(0, 3);
  return (
    <div className="calc-result-grid">
      {bpsVals?.bpc ? (
        <div className="calc-kpi">
          <span className="calc-kpi-label">BPC (BPS)</span>
          <span className="calc-kpi-val">{fmtUyuExact(bpsVals.bpc)}</span>
        </div>
      ) : null}
      {bpsVals?.smn ? (
        <div className="calc-kpi">
          <span className="calc-kpi-label">Salario Mínimo Nacional</span>
          <span className="calc-kpi-val">{fmtUyuExact(bpsVals.smn)}</span>
        </div>
      ) : null}
      {fuels.map((c, idx) => (
        <div key={`${c.producto}-${idx}`} className="calc-kpi">
          <span className="calc-kpi-label">{c.producto}</span>
          <span className="calc-kpi-val">
            $U {Number(c.precio_ppi_consumidor_uyu ?? 0).toFixed(2).replace(".", ",")}
          </span>
        </div>
      ))}
    </div>
  );
}

export function CotizacionesPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [amount, setAmount] = useState(100);
  const [unit, setUnit] = useState("UI");
  const [eco, setEco] = useState<EconomiaResponse | null>(null);
  const [params, setParams] = useState<ParametrosResponse | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let active = true;
    void Promise.allSettled([fetchEconomia(), fetchParametros()]).then(([eRes, pRes]) => {
      if (!active) {
        return;
      }
      if (eRes.status === "fulfilled") {
        setEco(eRes.value);
      }
      if (pRes.status === "fulfilled") {
        setParams(pRes.value);
      }
      setLoaded(true);
    });
    return () => {
      active = false;
    };
  }, []);

  const rates = eco?.bcu?.cotizaciones ?? [];
  const cierre = eco?.bcu?.fecha_cierre ?? "";
  const conv = computeConversionSummary(eco, amount, unit, loaded);

  return (
    <div className="surface-card calc-panel">
      <div>
        <h2 className="surface-title">Cotizaciones y valores oficiales</h2>
        <p className="surface-muted">
          Cierre diario del BCU, valores vigentes del BPS (BPC, Salario Mínimo), combustibles y
          datos macro.
        </p>
      </div>
      <div className="calc-form-grid">
        <label className="calc-field">
          <span className="calc-label">Monto</span>
          <input
            type="number"
            className="input-modern"
            min="0"
            value={amount}
            onChange={(e) => setAmount(Math.max(0, Number(e.target.value)))}
          />
        </label>
        <label className="calc-field">
          <span className="calc-label">Unidad o moneda</span>
          <select className="input-modern" value={unit} onChange={(e) => setUnit(e.target.value)}>
            <option value="UI">UI — Unidad Indexada</option>
            <option value="UR">UR — Unidad Reajustable</option>
            <option value="USD">USD — Dólar USA</option>
            <option value="EUR">EUR — Euro</option>
            <option value="BRL">BRL — Real brasileño</option>
            <option value="ARS">ARS — Peso argentino</option>
            <option value="UYU">UYU — Pesos a UI / UR / USD</option>
          </select>
        </label>
      </div>
      <div className="calc-presets">
        {BCU_PRESETS.map((p) => (
          <button
            key={p.label}
            type="button"
            className={`calc-preset-btn${amount === p.amount && unit === p.unit ? " is-active" : ""}`}
            onClick={() => {
              setAmount(p.amount);
              setUnit(p.unit);
            }}
          >
            {p.label}
          </button>
        ))}
      </div>
      <div className="calc-summary-banner">
        <span className="calc-summary-kicker">Equivalente oficial</span>
        <span className="calc-summary-value">{conv.value}</span>
        <span className="calc-summary-sub">{conv.sub}</span>
      </div>
      <div className="calc-result-grid">
        {rates.map((r) => (
          <div key={r.iso} className="calc-kpi">
            <span className="calc-kpi-label">{r.nombre}</span>
            <span className="calc-kpi-val">
              $U {Number(r.valor_uyu).toLocaleString("es-UY", { minimumFractionDigits: 2, maximumFractionDigits: 4 })}
            </span>
            <span className="calc-kpi-sub">Cierre: {r.fecha ?? cierre}</span>
          </div>
        ))}
      </div>
      <h3 className="surface-title" style={{ margin: "12px 0 4px", fontSize: 15 }}>
        Valores oficiales vigentes (BPS y combustibles)
      </h3>
      <BpsParamsGrid params={params} />
      <div className="calc-footer-row">
        <p className="calc-note">Fuente: Banco Central del Uruguay, BPS, URSEA/ANCAP, INE y MEF.</p>
        <button
          type="button"
          className="btn-text-accent"
          onClick={() => onNavigate(buildAssistantHref("¿Cómo vienen el dólar, la UI, la UR y la inflación en Uruguay?", "economia"))}
        >
          Consultar sobre economía →
        </button>
      </div>
    </div>
  );
}

const SALUD_ROWS: ReadonlyArray<{
  group?: string;
  label?: string;
  cat?: "espera" | "tasas";
  code?: string;
  best?: "min" | "max";
}> = [
  { group: "Tiempos de espera promedio (días)" },
  { label: "Medicina General", cat: "espera", code: "te_mg_sindisc_pres_telem", best: "min" },
  { label: "Pediatría", cat: "espera", code: "te_ped_sindisc_pres_telem", best: "min" },
  { label: "Ginecología", cat: "espera", code: "te_gine_sindisc_pres_telem", best: "min" },
  { label: "Cardiología", cat: "espera", code: "te_cardio_sindisc_pres_telem", best: "min" },
  { group: "Precios oficiales FONASA ($U)" },
  { label: "Ticket medicamentos general", cat: "tasas", code: "med_general_fonasa", best: "min" },
  { label: "Consulta Medicina General", cat: "tasas", code: "cons_mg_fonasa", best: "min" },
  { label: "Urgencia centralizada", cat: "tasas", code: "urgencia_central_fonasa", best: "min" },
  { label: "Ecografía simple", cat: "tasas", code: "ecografia_fonasa", best: "min" },
];

export function MutualistasPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [list, setList] = useState<SaludPrestador[]>([]);
  const [sel, setSel] = useState<[string, string, string]>(["", "", ""]);

  useEffect(() => {
    let active = true;
    fetchSaludPrestadores(60)
      .then((res) => {
        if (!active) {
          return;
        }
        const items = res.prestadores;
        setList(items);
        setSel([
          items[0]?.id_institucion ?? "",
          items[1]?.id_institucion ?? "",
          items[2]?.id_institucion ?? "",
        ]);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const byId = new Map(list.map((p) => [p.id_institucion, p]));
  const chosen = [...new Set(sel)]
    .map((id) => byId.get(id))
    .filter((p): p is SaludPrestador => p !== undefined);

  return (
    <div className="surface-card calc-panel">
      <div>
        <h2 className="surface-title">Comparador de mutualistas y ASSE</h2>
        <p className="surface-muted">
          Elegí hasta 3 prestadores para comparar usuarios, tiempos de espera y precios oficiales de
          tickets y órdenes (MSP — A tu Servicio).
        </p>
      </div>
      <div className="salud-select-row">
        {[0, 1, 2].map((idx) => (
          <label key={idx} className="calc-field">
            <span className="calc-label">Prestador {idx + 1}</span>
            <select
              className="input-modern"
              value={sel[idx] ?? ""}
              onChange={(e) => {
                const next: [string, string, string] = [...sel];
                next[idx] = e.target.value;
                setSel(next);
              }}
            >
              {list.map((p) => (
                <option key={p.id_institucion} value={p.id_institucion}>
                  {p.nombre} ({fmtInt(p.total_usuarios)})
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <div className="salud-compare-wrap">
        {chosen.length === 0 ? (
          <div className="skeleton skeleton-card" />
        ) : (
          <table className="salud-table">
            <thead>
              <tr>
                <th>Indicador</th>
                {chosen.map((p) => (
                  <th key={p.id_institucion}>{p.nombre}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr className="salud-group-row">
                <td colSpan={chosen.length + 1}>General</td>
              </tr>
              <tr>
                <td>Total de usuarios</td>
                {chosen.map((p) => (
                  <td key={p.id_institucion}>{fmtInt(p.total_usuarios)}</td>
                ))}
              </tr>
              {SALUD_ROWS.map((row, rIdx) => {
                if (row.group) {
                  return (
                    <tr key={rIdx} className="salud-group-row">
                      <td colSpan={chosen.length + 1}>{row.group}</td>
                    </tr>
                  );
                }
                const cells = chosen.map((p) => {
                  const arr = row.cat === "tasas" ? p.tasas : p.espera;
                  const ind = arr.find((x) => x.indicador.includes(row.code ?? ""));
                  if (!ind || ind.valor === null) {
                    return { val: null, txt: "s/d" };
                  }
                  const txt =
                    row.cat === "tasas"
                      ? fmtUyuExact(ind.valor)
                      : `${Number(ind.valor).toFixed(1).replace(".", ",")} días`;
                  return { val: Number(ind.valor), txt };
                });
                const vals = cells.map((c) => c.val).filter((v): v is number => v !== null);
                const bestVal = vals.length >= 2 ? Math.min(...vals) : null;
                return (
                  <tr key={rIdx}>
                    <td>{row.label}</td>
                    {cells.map((c, cIdx) => (
                      <td
                        key={cIdx}
                        className={bestVal !== null && c.val === bestVal ? "salud-val-best" : ""}
                      >
                        {c.txt}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
      <div className="calc-footer-row">
        <p className="calc-note">
          Fuente: Ministerio de Salud Pública (A tu Servicio). Cada indicador muestra su último año
          publicado.
        </p>
        <button
          type="button"
          className="btn-text-accent"
          onClick={() => onNavigate(buildAssistantHref("Compará los tiempos de espera y tickets de las principales mutualistas de Uruguay.", "salud"))}
        >
          Comparar en detalle con el asistente →
        </button>
      </div>
    </div>
  );
}
