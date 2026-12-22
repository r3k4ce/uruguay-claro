import { useState } from "react";
import type { OfficialDocRequest } from "../components/OfficialDocModal";
import { buildAssistantHref } from "../router";
import { ClimaPanel, TarifasPanel } from "./servicios/ClimaTarifasPanels";
import { EducacionPanel, SaludCoberturaPanel } from "./servicios/SaludEducacionPanels";
import { RupePanel, SeguridadPanel } from "./servicios/SeguridadRupePanels";

type ServicioTab =
  | "clima"
  | "tarifas"
  | "cobertura_salud"
  | "educacion"
  | "seguridad"
  | "rupe";

const SERV_TABS: ReadonlyArray<{ id: ServicioTab; label: string }> = [
  { id: "clima", label: "Clima (INUMET)" },
  { id: "tarifas", label: "Tarifas UTE y SUCIVE" },
  { id: "cobertura_salud", label: "Salud (PIAS / FTM)" },
  { id: "educacion", label: "Centros ANEP" },
  { id: "seguridad", label: "Seguridad (MI)" },
  { id: "rupe", label: "Proveedores (RUPE)" },
];

const TAB_SET = new Set<string>(SERV_TABS.map((t) => t.id));

function initialTab(search: string): ServicioTab {
  const raw = new URLSearchParams(search).get("tab") ?? "";
  return TAB_SET.has(raw) ? (raw as ServicioTab) : "clima";
}

export function ServiciosPage({
  search = "",
  onNavigate,
  onOpenDoc,
}: {
  search?: string;
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const [tab, setTab] = useState<ServicioTab>(() => initialTab(search));
  const [visited, setVisited] = useState<ReadonlySet<ServicioTab>>(
    () => new Set([initialTab(search)]),
  );

  function selectTab(next: ServicioTab): void {
    setTab(next);
    setVisited((prev) => (prev.has(next) ? prev : new Set([...prev, next])));
  }

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Servicios y País</h1>
          <p className="explorer-subtitle">
            Clima e INUMET, tarifas públicas, cobertura de salud (PIAS / FTM / FNR), centros ANEP,
            seguridad y proveedores del Estado (RUPE).
          </p>
        </div>
        <button
          type="button"
          className="btn-outline-modern"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                "Ayudame a consultar servicios públicos de Uruguay (INUMET, UTE, SUCIVE, salud PIAS/FTM, ANEP, seguridad o RUPE).",
                "all",
              ),
            )
          }
        >
          Consultar con el Asistente →
        </button>
      </header>

      <div className="seg-tabs" role="tablist" aria-label="Servicios públicos">
        {SERV_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={`seg-tab${tab === t.id ? " is-active" : ""}`}
            onClick={() => selectTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {visited.has("clima") ? (
        <div hidden={tab !== "clima"}>
          <ClimaPanel onOpenDoc={onOpenDoc} />
        </div>
      ) : null}
      {visited.has("tarifas") ? (
        <div hidden={tab !== "tarifas"}>
          <TarifasPanel onNavigate={onNavigate} />
        </div>
      ) : null}
      {visited.has("cobertura_salud") ? (
        <div hidden={tab !== "cobertura_salud"}>
          <SaludCoberturaPanel onNavigate={onNavigate} onOpenDoc={onOpenDoc} />
        </div>
      ) : null}
      {visited.has("educacion") ? (
        <div hidden={tab !== "educacion"}>
          <EducacionPanel />
        </div>
      ) : null}
      {visited.has("seguridad") ? (
        <div hidden={tab !== "seguridad"}>
          <SeguridadPanel />
        </div>
      ) : null}
      {visited.has("rupe") ? (
        <div hidden={tab !== "rupe"}>
          <RupePanel onNavigate={onNavigate} />
        </div>
      ) : null}
    </>
  );
}
