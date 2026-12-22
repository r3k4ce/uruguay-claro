import { useEffect, useState } from "react";
import { runCalculo } from "../../api/legacy";
import { fmtUyuExact } from "../../lib/format";
import { buildAssistantHref } from "../../router";

const SUELDO_PRESETS = [45000, 80000, 120000, 180000] as const;

interface SueldoResult {
  sueldo_liquido?: number;
  liquido_estimado?: number;
  total_descuentos?: number;
  tasa_efectiva_total_pct?: number;
  tasa_fonasa_pct?: number;
  bps_jubilatorio?: number;
  fonasa?: number;
  irpf?: number;
  frl?: number;
  iass?: number;
  bpc_usada?: number;
  fecha_valores_bps?: string;
}

function formatSueldoLoaded(
  isIass: boolean,
  nominal: number,
  data: SueldoResult,
): { value: string; sub: string } {
  const bpcFmt = data.bpc_usada ? fmtUyuExact(data.bpc_usada) : "";
  if (isIass) {
    const val = data.liquido_estimado ?? nominal - Number(data.iass ?? 0);
    return { value: fmtUyuExact(val), sub: `IASS: ${fmtUyuExact(data.iass ?? 0)} · BPC vigente ${bpcFmt}` };
  }
  const pct = Number(data.tasa_efectiva_total_pct ?? 0).toFixed(1).replace(".", ",");
  return {
    value: fmtUyuExact(data.sueldo_liquido ?? 0),
    sub: `Descuentos totales: ${fmtUyuExact(data.total_descuentos ?? 0)} (${pct}%) · BPC ${bpcFmt}`,
  };
}

function formatSueldoBanner(
  mode: "sueldo_liquido" | "iass",
  nominal: number,
  data: SueldoResult | null,
  error: boolean,
): { kicker: string; value: string; sub: string } {
  const isIass = mode === "iass";
  const kicker = isIass
    ? "Jubilación líquida estimada (antes de FONASA pasivo)"
    : "Sueldo líquido estimado en mano";
  if (error) {
    return {
      kicker,
      value: "—",
      sub: "No se pudo calcular en este momento. Probá consultarlo en el asistente.",
    };
  }
  if (!data) {
    return { kicker, value: "—", sub: "Calculando con valores oficiales vigentes del BPS…" };
  }
  return { kicker, ...formatSueldoLoaded(isIass, nominal, data) };
}

function IassKpis({ nominal, data }: { nominal: number; data: SueldoResult }) {
  const bpcVal = Number(data.bpc_usada ?? 6864);
  const iass = Number(data.iass ?? 0);
  const pct = nominal > 0 ? ((iass / nominal) * 100).toFixed(1).replace(".", ",") : "0,0";
  return (
    <div className="calc-result-grid">
      <div className="calc-kpi">
        <span className="calc-kpi-label">IASS mensual (Ley 20.124)</span>
        <span className="calc-kpi-val">{fmtUyuExact(iass)}</span>
        <span className="calc-kpi-sub">Tasa efectiva: {pct}%</span>
      </div>
      <div className="calc-kpi">
        <span className="calc-kpi-label">Franja no imponible (9 BPC)</span>
        <span className="calc-kpi-val">{fmtUyuExact(bpcVal * 9)}</span>
        <span className="calc-kpi-sub">Montos hasta ese valor no pagan IASS.</span>
      </div>
      <div className="calc-kpi">
        <span className="calc-kpi-label">Nominal ingresado</span>
        <span className="calc-kpi-val">{fmtUyuExact(nominal)}</span>
        <span className="calc-kpi-sub">Pasividad mensual antes de descuentos.</span>
      </div>
      <div className="calc-kpi">
        <span className="calc-kpi-label">BPC vigente</span>
        <span className="calc-kpi-val">{fmtUyuExact(bpcVal)}</span>
        <span className="calc-kpi-sub">Base oficial del BPS.</span>
      </div>
    </div>
  );
}

function formatFamiliaSub(conyuge: boolean, hijos: number): string {
  const base = conyuge ? "Con cónyuge" : "Sin cónyuge";
  return hijos > 0 ? `${base} · ${hijos} hijo${hijos === 1 ? "" : "s"}` : base;
}

function SueldoKpis({
  mode,
  nominal,
  hijos,
  conyuge,
  data,
}: {
  mode: "sueldo_liquido" | "iass";
  nominal: number;
  hijos: number;
  conyuge: boolean;
  data: SueldoResult;
}) {
  if (mode === "iass") {
    return <IassKpis nominal={nominal} data={data} />;
  }
  const fonasaPct = Number(data.tasa_fonasa_pct ?? 0).toFixed(1).replace(".", ",");
  const irpf = Number(data.irpf ?? 0);
  return (
    <div className="calc-result-grid">
      <div className="calc-kpi">
        <span className="calc-kpi-label">Aporte jubilatorio (BPS)</span>
        <span className="calc-kpi-val">{fmtUyuExact(data.bps_jubilatorio ?? 0)}</span>
        <span className="calc-kpi-sub">15% (topeado Ley 16.713)</span>
      </div>
      <div className="calc-kpi">
        <span className="calc-kpi-label">FONASA ({fonasaPct}%)</span>
        <span className="calc-kpi-val">{fmtUyuExact(data.fonasa ?? 0)}</span>
        <span className="calc-kpi-sub">{formatFamiliaSub(conyuge, hijos)}</span>
      </div>
      <div className="calc-kpi">
        <span className="calc-kpi-label">IRPF mensual</span>
        <span className="calc-kpi-val">{fmtUyuExact(irpf)}</span>
        <span className="calc-kpi-sub">
          {irpf > 0 ? "Con deducciones aplicadas." : "Exento por franja / deducciones."}
        </span>
      </div>
      <div className="calc-kpi">
        <span className="calc-kpi-label">FRL (0,1%)</span>
        <span className="calc-kpi-val">{fmtUyuExact(data.frl ?? 0)}</span>
        <span className="calc-kpi-sub">Fondo de Reconversión Laboral.</span>
      </div>
    </div>
  );
}

export function SueldoPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [mode, setMode] = useState<"sueldo_liquido" | "iass">("sueldo_liquido");
  const [nominal, setNominal] = useState(80000);
  const [hijos, setHijos] = useState(0);
  const [hipoteca, setHipoteca] = useState(0);
  const [conyuge, setConyuge] = useState(false);
  const [data, setData] = useState<SueldoResult | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      const payload =
        mode === "iass"
          ? { tipo: "iass", nominal_uyu: nominal }
          : {
              tipo: "sueldo_liquido",
              nominal_uyu: nominal,
              hijos,
              conyuge_a_cargo: conyuge,
              cuota_hipoteca_mensual_uyu: hipoteca,
            };
      runCalculo<SueldoResult>(payload)
        .then((res) => {
          if (active) {
            setData(res);
            setError(false);
          }
        })
        .catch(() => {
          if (active) {
            setError(true);
            setData(null);
          }
        });
    }, 120);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [conyuge, hijos, hipoteca, mode, nominal]);

  const isIass = mode === "iass";
  const banner = formatSueldoBanner(mode, nominal, data, error);

  return (
    <div className="surface-card calc-panel">
      <div>
        <h2 className="surface-title">Calculadora de sueldo líquido y jubilación</h2>
        <p className="surface-muted">
          Estimación exacta con BPC, topes BPS, FONASA, FRL, IRPF e IASS vigentes en Uruguay.
        </p>
      </div>
      <div className="seg-tabs" style={{ marginBottom: 0 }} role="tablist" aria-label="Tipo de ingreso">
        <button
          type="button"
          className={`seg-tab${!isIass ? " is-active" : ""}`}
          onClick={() => setMode("sueldo_liquido")}
        >
          Trabajador (IRPF)
        </button>
        <button
          type="button"
          className={`seg-tab${isIass ? " is-active" : ""}`}
          onClick={() => setMode("iass")}
        >
          Jubilado (IASS)
        </button>
      </div>
      <div className="calc-form-grid">
        <label className="calc-field">
          <span className="calc-label">
            {isIass ? "Jubilación nominal mensual ($U)" : "Sueldo nominal mensual ($U)"}
          </span>
          <input
            type="number"
            className="input-modern"
            min="0"
            step="1000"
            value={nominal}
            onChange={(e) => setNominal(Math.max(0, Number(e.target.value)))}
          />
        </label>
        {!isIass ? (
          <>
            <label className="calc-field">
              <span className="calc-label">Hijos a cargo</span>
              <input
                type="number"
                className="input-modern"
                min="0"
                max="10"
                value={hijos}
                onChange={(e) => setHijos(Math.max(0, Math.min(10, Number(e.target.value))))}
              />
            </label>
            <label className="calc-field">
              <span className="calc-label">Cuota hipotecaria ($U / mes)</span>
              <input
                type="number"
                className="input-modern"
                min="0"
                step="1000"
                value={hipoteca}
                onChange={(e) => setHipoteca(Math.max(0, Number(e.target.value)))}
              />
            </label>
          </>
        ) : null}
      </div>
      {!isIass ? (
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
            checked={conyuge}
            onChange={(e) => setConyuge(e.target.checked)}
            style={{ width: 16, height: 16, accentColor: "var(--accent)" }}
          />
          <span>Cónyuge o concubino a cargo en FONASA</span>
        </label>
      ) : null}
      <div className="calc-presets">
        {SUELDO_PRESETS.map((val) => (
          <button
            key={val}
            type="button"
            className={`calc-preset-btn${nominal === val ? " is-active" : ""}`}
            onClick={() => setNominal(val)}
          >
            {fmtUyuExact(val)}
          </button>
        ))}
      </div>
      <div className="calc-summary-banner">
        <span className="calc-summary-kicker">{banner.kicker}</span>
        <span className="calc-summary-value">{banner.value}</span>
        <span className="calc-summary-sub">{banner.sub}</span>
      </div>
      {data ? (
        <SueldoKpis mode={mode} nominal={nominal} hijos={hijos} conyuge={conyuge} data={data} />
      ) : null}
      <div className="calc-footer-row">
        <p className="calc-note">
          Calculado con la BPC y topes vigentes del BPS, Ley 18.083 y Ley 20.124.
        </p>
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Explicame los descuentos de mi recibo para un nominal de ${fmtUyuExact(nominal)}.`,
                "leyes",
              ),
            )
          }
        >
          Explicar mi recibo en claro →
        </button>
      </div>
    </div>
  );
}
