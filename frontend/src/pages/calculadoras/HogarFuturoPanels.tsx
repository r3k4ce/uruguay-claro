import { useEffect, useState } from "react";
import { runCalculo } from "../../api/legacy";
import { fmtInt, fmtUyuExact } from "../../lib/format";
import { buildAssistantHref } from "../../router";

type HogarMode = "tarifa_ute" | "reajuste_alquiler" | "multa_sucive";
type FuturoMode = "edad_jubilatoria" | "regimen_independiente";

interface HogarResponse {
  tarifa_recomendada?: string;
  tarifas_vigentes?: { vigencia?: string };
  ahorro_mensual_uyu?: number;
  ahorro_anual_uyu?: number;
  simple_total_uyu?: number;
  doble_horario_total_uyu?: number;
  pct_punta_ingresado?: number;
  nuevo_alquiler_uyu?: number;
  aumento_uyu?: number;
  variacion_aplicada_pct?: number;
  indice_usado?: string;
  alquiler_actual_uyu?: number;
  unidades_ur?: number;
  multa_uyu?: number;
  ur_valor_uyu?: number;
  calendario_anio?: string;
  patente?: {
    pago_contado_anual_20pct_off_uyu?: number;
    ahorro_contado_uyu?: number;
    anual_nominal_uyu?: number;
    cuota_en_fecha_10pct_off_uyu?: number;
    cuota_bimestral_nominal_uyu?: number;
  };
}

interface FuturoResponse {
  regimen_aplicable?: string;
  edad_minima_comun?: number;
  anio_estimado_retiro?: number;
  anios_para_edad_minima?: number;
  servicios_totales_computados?: number;
  cumple_servicios_comun?: boolean;
  servicios_faltantes_para_30?: number;
  edad_aprox_actual?: number;
  regimen_sugerido?: string;
  facturacion_anual_uyu?: number;
  facturacion_anual_ui?: number;
  comparativa?: Array<{
    regimen: string;
    elegible: boolean;
    costo_mensual_estimado_uyu?: number | null;
    detalle?: string;
    motivo_no_elegible?: string;
  }>;
}

function formatHogarBanner(mode: HogarMode, data: HogarResponse | null, error: string) {
  if (!data) {
    return { value: "—", sub: error || "Calculando con valores oficiales vigentes…" };
  }
  if (mode === "tarifa_ute") {
    return {
      value: data.tarifa_recomendada === "doble_horario" ? "Doble Horario" : "Residencial Simple",
      sub: `Ahorro estimado: ${fmtUyuExact(data.ahorro_mensual_uyu)} / mes`,
    };
  }
  if (mode === "reajuste_alquiler") {
    return {
      value: fmtUyuExact(data.nuevo_alquiler_uyu),
      sub: `Aumento de ${fmtUyuExact(data.aumento_uyu)} (${data.variacion_aplicada_pct}%)`,
    };
  }
  return {
    value: fmtUyuExact(data.multa_uyu),
    sub: `UR vigente: ${fmtUyuExact(data.ur_valor_uyu)}`,
  };
}

function HogarFields({
  mode,
  kwh,
  pot,
  punta,
  alquiler,
  regimen,
  ur,
  patente,
  onKwh,
  onPot,
  onPunta,
  onAlquiler,
  onRegimen,
  onUr,
  onPatente,
}: {
  mode: HogarMode;
  kwh: number;
  pot: number;
  punta: number;
  alquiler: number;
  regimen: string;
  ur: number;
  patente: number;
  onKwh: (v: number) => void;
  onPot: (v: number) => void;
  onPunta: (v: number) => void;
  onAlquiler: (v: number) => void;
  onRegimen: (v: string) => void;
  onUr: (v: number) => void;
  onPatente: (v: number) => void;
}) {
  if (mode === "tarifa_ute") {
    return (
      <>
        <label className="calc-field">
          <span className="calc-label">Consumo mensual (kWh)</span>
          <input type="number" className="input-modern" value={kwh} onChange={(e) => onKwh(Math.max(0, Number(e.target.value)))} />
        </label>
        <label className="calc-field">
          <span className="calc-label">Potencia contratada (kW)</span>
          <input type="number" className="input-modern" step="0.1" value={pot} onChange={(e) => onPot(Math.max(1, Number(e.target.value)))} />
        </label>
        <label className="calc-field">
          <span className="calc-label">% consumo en Punta (17–23 h)</span>
          <input type="number" className="input-modern" min="0" max="100" value={punta} onChange={(e) => onPunta(Math.max(0, Math.min(100, Number(e.target.value))))} />
        </label>
      </>
    );
  }
  if (mode === "reajuste_alquiler") {
    return (
      <>
        <label className="calc-field">
          <span className="calc-label">Alquiler actual mensual ($U)</span>
          <input type="number" className="input-modern" value={alquiler} onChange={(e) => onAlquiler(Math.max(0, Number(e.target.value)))} />
        </label>
        <label className="calc-field">
          <span className="calc-label">Régimen del contrato</span>
          <select className="input-modern" value={regimen} onChange={(e) => onRegimen(e.target.value)}>
            <option value="ley_14219">Ley 14.219 (UR / URA)</option>
            <option value="luc_ipc">LUC (IPC interanual)</option>
            <option value="luc_ui">LUC (UI)</option>
            <option value="luc_ur">LUC (UR)</option>
          </select>
        </label>
      </>
    );
  }
  return (
    <>
      <label className="calc-field">
        <span className="calc-label">Multa en UR (ej.: 5)</span>
        <input type="number" className="input-modern" step="0.5" value={ur} onChange={(e) => onUr(Math.max(0, Number(e.target.value)))} />
      </label>
      <label className="calc-field">
        <span className="calc-label">Patente anual ($U, opcional)</span>
        <input type="number" className="input-modern" step="500" value={patente} onChange={(e) => onPatente(Math.max(0, Number(e.target.value)))} />
      </label>
    </>
  );
}

function HogarCards({ mode, data }: { mode: HogarMode; data: HogarResponse | null }) {
  if (!data) {
    return null;
  }
  if (mode === "tarifa_ute") {
    return (
      <div className="calc-result-grid">
        <div className="calc-stat-card">
          <span className="calc-stat-lbl">Residencial Simple</span>
          <span className="calc-stat-val">{fmtUyuExact(data.simple_total_uyu)}</span>
        </div>
        <div className="calc-stat-card">
          <span className="calc-stat-lbl">Doble Horario</span>
          <span className="calc-stat-val">{fmtUyuExact(data.doble_horario_total_uyu)}</span>
        </div>
      </div>
    );
  }
  if (mode === "multa_sucive" && data.patente) {
    return (
      <div className="calc-result-grid">
        <div className="calc-stat-card">
          <span className="calc-stat-lbl">Patente anual contado (-20%)</span>
          <span className="calc-stat-val">
            {fmtUyuExact(data.patente.pago_contado_anual_20pct_off_uyu)}
          </span>
        </div>
        <div className="calc-stat-card">
          <span className="calc-stat-lbl">Cuota bimestral en fecha (-10%)</span>
          <span className="calc-stat-val">
            {fmtUyuExact(data.patente.cuota_en_fecha_10pct_off_uyu)}
          </span>
        </div>
      </div>
    );
  }
  return null;
}

export function HogarPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [mode, setMode] = useState<HogarMode>("tarifa_ute");
  const [kwh, setKwh] = useState(420);
  const [pot, setPot] = useState(3.7);
  const [punta, setPunta] = useState(25);
  const [alquiler, setAlquiler] = useState(25000);
  const [regimen, setRegimen] = useState("ley_14219");
  const [ur, setUr] = useState(5);
  const [patente, setPatente] = useState(24000);
  const [data, setData] = useState<HogarResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      const payload =
        mode === "tarifa_ute"
          ? { tipo: mode, consumo_kwh: kwh, potencia_kw: pot, pct_punta: punta }
          : mode === "reajuste_alquiler"
            ? { tipo: mode, alquiler_actual_uyu: alquiler, regimen }
            : { tipo: mode, unidades_ur: ur, patente_anual_uyu: patente };
      runCalculo<HogarResponse>(payload)
        .then((res) => {
          if (active) {
            setData(res);
            setError("");
          }
        })
        .catch((err: unknown) => {
          if (active) {
            setError(err instanceof Error ? err.message : "No se pudo completar el cálculo.");
            setData(null);
          }
        });
    }, 150);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [alquiler, kwh, mode, patente, pot, punta, regimen, ur]);

  const banner = formatHogarBanner(mode, data, error);

  return (
    <div className="surface-card calc-panel">
      <div>
        <h2 className="surface-title">Hogar: UTE, alquileres y SUCIVE</h2>
        <p className="surface-muted">
          Simulá tu tarifa eléctrica con el pliego UTE vigente, estimá el reajuste anual de tu
          alquiler o convertí multas en UR y bonificaciones de patente.
        </p>
      </div>
      <div className="seg-tabs" style={{ marginBottom: 0 }}>
        <button
          type="button"
          className={`seg-tab${mode === "tarifa_ute" ? " is-active" : ""}`}
          onClick={() => setMode("tarifa_ute")}
        >
          Simulador UTE
        </button>
        <button
          type="button"
          className={`seg-tab${mode === "reajuste_alquiler" ? " is-active" : ""}`}
          onClick={() => setMode("reajuste_alquiler")}
        >
          Reajuste de alquiler
        </button>
        <button
          type="button"
          className={`seg-tab${mode === "multa_sucive" ? " is-active" : ""}`}
          onClick={() => setMode("multa_sucive")}
        >
          Multas y Patente
        </button>
      </div>
      <div className="calc-form-grid">
        <HogarFields
          mode={mode}
          kwh={kwh}
          pot={pot}
          punta={punta}
          alquiler={alquiler}
          regimen={regimen}
          ur={ur}
          patente={patente}
          onKwh={setKwh}
          onPot={setPot}
          onPunta={setPunta}
          onAlquiler={setAlquiler}
          onRegimen={setRegimen}
          onUr={setUr}
          onPatente={setPatente}
        />
      </div>
      <div className="calc-summary-banner">
        <span className="calc-summary-kicker">
          {error ? "Error de cálculo" : "Resultado estimado"}
        </span>
        <span className="calc-summary-value">{banner.value}</span>
        <span className="calc-summary-sub">{banner.sub}</span>
      </div>
      <HogarCards mode={mode} data={data} />
      <div className="calc-footer-row">
        <p className="calc-note">Fuente: Pliego Tarifario UTE 2026, BCU, INE y SUCIVE.</p>
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(buildAssistantHref("Explicame cómo ahorrar en UTE o cómo se reajusta un alquiler en Uruguay.", "economia"))
          }
        >
          Explicar mi resultado →
        </button>
      </div>
    </div>
  );
}

function formatFuturoBanner(mode: FuturoMode, data: FuturoResponse | null) {
  const kicker =
    mode === "edad_jubilatoria"
      ? (data?.regimen_aplicable ?? "Ley 20.130")
      : "Régimen inicial sugerido (orientativo)";
  if (!data) {
    return { kicker, value: "—", sub: "Calculando con normas vigentes…" };
  }
  if (mode === "edad_jubilatoria") {
    return {
      kicker,
      value: `${data.edad_minima_comun} años (${data.anio_estimado_retiro})`,
      sub: `Servicios computados: ${data.servicios_totales_computados} años`,
    };
  }
  return {
    kicker,
    value: data.regimen_sugerido ?? "Evaluar opciones",
    sub: `Facturación anual: ${fmtUyuExact(data.facturacion_anual_uyu)} (${fmtInt(data.facturacion_anual_ui)} UI)`,
  };
}

export function FuturoPanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [mode, setMode] = useState<FuturoMode>("edad_jubilatoria");
  const [anioNac, setAnioNac] = useState(1976);
  const [servicios, setServicios] = useState(25);
  const [hijos, setHijos] = useState(0);
  const [facturacion, setFacturacion] = useState(75000);
  const [actividad, setActividad] = useState("comercio_oficio");
  const [data, setData] = useState<FuturoResponse | null>(null);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      const payload =
        mode === "edad_jubilatoria"
          ? { tipo: mode, anio_nacimiento: anioNac, anios_servicios: servicios, hijos_computados: hijos }
          : { tipo: mode, facturacion_mensual_uyu: facturacion, actividad, hijos };
      runCalculo<FuturoResponse>(payload)
        .then((res) => {
          if (active) {
            setData(res);
          }
        })
        .catch(() => {
          if (active) {
            setData(null);
          }
        });
    }, 150);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [actividad, anioNac, facturacion, hijos, mode, servicios]);

  const banner = formatFuturoBanner(mode, data);

  return (
    <div className="surface-card calc-panel">
      <div>
        <h2 className="surface-title">Jubilación y emprendedores</h2>
        <p className="surface-muted">
          Consultá tu edad jubilatoria según la Ley 20.130 o compará regímenes para trabajar
          independiente (Monotributo, Literal E, Unipersonal y SAS).
        </p>
      </div>
      <div className="seg-tabs" style={{ marginBottom: 0 }}>
        <button
          type="button"
          className={`seg-tab${mode === "edad_jubilatoria" ? " is-active" : ""}`}
          onClick={() => setMode("edad_jubilatoria")}
        >
          Edad jubilatoria
        </button>
        <button
          type="button"
          className={`seg-tab${mode === "regimen_independiente" ? " is-active" : ""}`}
          onClick={() => setMode("regimen_independiente")}
        >
          Independientes
        </button>
      </div>
      <div className="calc-form-grid">
        {mode === "edad_jubilatoria" ? (
          <>
            <label className="calc-field">
              <span className="calc-label">Año de nacimiento</span>
              <input type="number" className="input-modern" value={anioNac} onChange={(e) => setAnioNac(Number(e.target.value))} />
            </label>
            <label className="calc-field">
              <span className="calc-label">Años aportados</span>
              <input type="number" className="input-modern" step="0.5" value={servicios} onChange={(e) => setServicios(Math.max(0, Number(e.target.value)))} />
            </label>
            <label className="calc-field">
              <span className="calc-label">Hijos computables (máx. 5)</span>
              <input type="number" className="input-modern" min="0" max="5" value={hijos} onChange={(e) => setHijos(Math.max(0, Math.min(5, Number(e.target.value))))} />
            </label>
          </>
        ) : (
          <>
            <label className="calc-field">
              <span className="calc-label">Facturación mensual ($U)</span>
              <input type="number" className="input-modern" step="2000" value={facturacion} onChange={(e) => setFacturacion(Math.max(0, Number(e.target.value)))} />
            </label>
            <label className="calc-field">
              <span className="calc-label">Tipo de actividad</span>
              <select className="input-modern" value={actividad} onChange={(e) => setActividad(e.target.value)}>
                <option value="comercio_oficio">Comercio u oficio</option>
                <option value="servicios_personales">Servicios personales / profesional</option>
              </select>
            </label>
          </>
        )}
      </div>
      <div className="calc-summary-banner">
        <span className="calc-summary-kicker">{banner.kicker}</span>
        <span className="calc-summary-value">{banner.value}</span>
        <span className="calc-summary-sub">{banner.sub}</span>
      </div>
      {mode === "regimen_independiente" && data?.comparativa ? (
        <div className="calc-result-grid">
          {data.comparativa.map((r) => (
            <div key={r.regimen} className="calc-stat-card" style={{ opacity: r.elegible ? 1 : 0.65 }}>
              <span className="calc-stat-lbl">
                {r.regimen} {r.elegible ? "· Elegible" : "· No aplica"}
              </span>
              <span className="calc-stat-val">
                {r.costo_mensual_estimado_uyu != null
                  ? `${fmtUyuExact(r.costo_mensual_estimado_uyu)}/mes`
                  : "A evaluar"}
              </span>
              <span className="calc-stat-sub">
                {r.elegible ? r.detalle : r.motivo_no_elegible ?? r.detalle}
              </span>
            </div>
          ))}
        </div>
      ) : null}
      <div className="calc-footer-row">
        <p className="calc-note">
          Orientativo según Ley 20.130 y valores vigentes del BPS y BCU. Confirmá siempre tu
          situación con BPS/DGI o tu contador.
        </p>
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref("Explicame qué diferencias hay entre Monotributo, Literal E y SAS en Uruguay.", "economia"),
            )
          }
        >
          Consultar en detalle →
        </button>
      </div>
    </div>
  );
}
