import { useState } from "react";
import { CotizacionesPanel, MutualistasPanel } from "./calculadoras/CotizacionesSaludPanels";
import { FuturoPanel, HogarPanel } from "./calculadoras/HogarFuturoPanels";
import { ImpuestosPanel } from "./calculadoras/ImpuestosPanel";
import { LaboralPanel, PlazosPanel } from "./calculadoras/PlazosLaboralPanels";
import { SueldoPanel } from "./calculadoras/SueldoPanel";

type CalcTab =
  | "impuestos"
  | "sueldo"
  | "plazos"
  | "laboral"
  | "hogar"
  | "futuro"
  | "cotizaciones"
  | "mutualistas";

const CALC_TABS: ReadonlyArray<{ id: CalcTab; label: string }> = [
  { id: "impuestos", label: "Tus impuestos" },
  { id: "sueldo", label: "Sueldo líquido" },
  { id: "plazos", label: "Días hábiles" },
  { id: "laboral", label: "Laboral" },
  { id: "hogar", label: "Alquiler y UTE" },
  { id: "futuro", label: "Jubilación y Emprendedores" },
  { id: "cotizaciones", label: "Cotizaciones y valores" },
  { id: "mutualistas", label: "Mutualistas" },
];

const TAB_SET = new Set<string>(CALC_TABS.map((t) => t.id));

function initialTabFromSearch(search: string): CalcTab {
  const raw = new URLSearchParams(search).get("tab") ?? "";
  return TAB_SET.has(raw) ? (raw as CalcTab) : "impuestos";
}

function ActiveCalcPanel({
  tab,
  onNavigate,
}: {
  tab: CalcTab;
  onNavigate: (to: string) => void;
}) {
  switch (tab) {
    case "impuestos":
      return <ImpuestosPanel onNavigate={onNavigate} />;
    case "sueldo":
      return <SueldoPanel onNavigate={onNavigate} />;
    case "plazos":
      return <PlazosPanel onNavigate={onNavigate} />;
    case "laboral":
      return <LaboralPanel onNavigate={onNavigate} />;
    case "hogar":
      return <HogarPanel onNavigate={onNavigate} />;
    case "futuro":
      return <FuturoPanel onNavigate={onNavigate} />;
    case "cotizaciones":
      return <CotizacionesPanel onNavigate={onNavigate} />;
    case "mutualistas":
      return <MutualistasPanel onNavigate={onNavigate} />;
  }
}

export function CalculadorasPage({
  search = "",
  onNavigate,
}: {
  search?: string;
  onNavigate: (to: string) => void;
}) {
  const [tab, setTab] = useState<CalcTab>(() => initialTabFromSearch(search));

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Calculadoras</h1>
          <p className="explorer-subtitle">
            Herramientas prácticas con valores oficiales en vivo del BPS, BCU, Presupuesto Nacional
            y leyes vigentes.
          </p>
        </div>
      </header>

      <div className="seg-tabs" role="tablist" aria-label="Tipos de calculadora">
        {CALC_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={`seg-tab${tab === t.id ? " is-active" : ""}`}
            onClick={() => setTab(t.id)}
          >
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      <ActiveCalcPanel tab={tab} onNavigate={onNavigate} />
    </>
  );
}
