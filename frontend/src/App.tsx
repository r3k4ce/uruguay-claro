import { useEffect, useState, type ReactElement } from "react";
import { fetchHealth, type HealthResponse } from "./api/client";
import AppShell from "./components/AppShell";
import { OfficialDocModal, type OfficialDocRequest } from "./components/OfficialDocModal";
import type { PdfSummaryRequest } from "./components/pdfModalContext";
import { PdfSummaryModal } from "./components/PdfSummaryModal";
import { AsistentePage } from "./pages/AsistentePage";
import { CalculadorasPage } from "./pages/CalculadorasPage";
import { CatalogoPage } from "./pages/CatalogoPage";
import { ConsumidorPage } from "./pages/ConsumidorPage";
import { ControlPage } from "./pages/ControlPage";
import { DigestoPage } from "./pages/DigestoPage";
import { EscritosPage } from "./pages/EscritosPage";
import { FuentesPage } from "./pages/FuentesPage";
import { HerramientasPage } from "./pages/HerramientasPage";
import { HomePage } from "./pages/HomePage";
import { JurisprudenciaPage } from "./pages/JurisprudenciaPage";
import { JutepPage } from "./pages/JutepPage";
import { LeyesPage } from "./pages/LeyesPage";
import { OrganismoPage } from "./pages/OrganismoPage";
import { OrganismosPage } from "./pages/OrganismosPage";
import { ParlamentoPage } from "./pages/ParlamentoPage";
import { PersonaPage } from "./pages/PersonaPage";
import { PersonasPage } from "./pages/PersonasPage";
import { PresupuestoPage } from "./pages/PresupuestoPage";
import { ProveedorPage } from "./pages/ProveedorPage";
import { ProveedoresPage } from "./pages/ProveedoresPage";
import { SalariosPage } from "./pages/SalariosPage";
import { SemanaPage } from "./pages/SemanaPage";
import { ServiciosPage } from "./pages/ServiciosPage";
import {
  buildAssistantHref,
  isToolRoute,
  routeToNavHref,
  useHubRouter,
  type HubRoute,
} from "./router";

const OFFLINE_HEALTH: HealthResponse = {
  status: "offline",
  project: "uruguay-claro",
};

function ToolRouteView({
  routeName,
  search,
  onNavigate,
  onOpenDoc,
}: {
  routeName: string;
  search: string;
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const routes: Record<string, () => ReactElement> = {
    leyes: () => <LeyesPage onNavigate={onNavigate} />,
    presupuesto: () => <PresupuestoPage onNavigate={onNavigate} />,
    catalogo: () => <CatalogoPage onNavigate={onNavigate} />,
    parlamento: () => <ParlamentoPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />,
    semana: () => <SemanaPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />,
    escritos: () => <EscritosPage onNavigate={onNavigate} />,
    calculadoras: () => <CalculadorasPage search={search} onNavigate={onNavigate} />,
    digesto: () => <DigestoPage onNavigate={onNavigate} />,
    salarios: () => <SalariosPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />,
    consumidor: () => <ConsumidorPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />,
    control: () => <ControlPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />,
    jurisprudencia: () => <JurisprudenciaPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />,
    servicios: () => <ServiciosPage search={search} onNavigate={onNavigate} onOpenDoc={onOpenDoc} />,
    fuentes: () => <FuentesPage onNavigate={onNavigate} />,
  };
  const render = routes[routeName];
  return render ? render() : <CalculadorasPage search={search} onNavigate={onNavigate} />;
}

function HubEntityRouteView({
  route,
  search,
  onNavigate,
  onReplaceUrl,
  onOpenPdfSummary,
}: {
  route: Exclude<HubRoute, { name: "herramientas" | "asistente" }>;
  search: string;
  onNavigate: (to: string) => void;
  onReplaceUrl: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  switch (route.name) {
    case "home":
      return <HomePage onNavigate={onNavigate} />;
    case "organismos":
      return <OrganismosPage onNavigate={onNavigate} />;
    case "organismo":
      return (
        <OrganismoPage
          slug={route.slug}
          search={search}
          onNavigate={onNavigate}
          onReplaceUrl={onReplaceUrl}
          onOpenPdfSummary={onOpenPdfSummary}
        />
      );
    case "proveedores":
      return <ProveedoresPage search={search} onNavigate={onNavigate} />;
    case "proveedor":
      return (
        <ProveedorPage
          rut={route.rut}
          search={search}
          onNavigate={onNavigate}
          onReplaceUrl={onReplaceUrl}
        />
      );
    case "personas":
      return <PersonasPage onNavigate={onNavigate} />;
    case "persona":
      return (
        <PersonaPage
          slug={route.slug}
          onNavigate={onNavigate}
          onOpenPdfSummary={onOpenPdfSummary}
        />
      );
    case "jutep":
      return (
        <JutepPage
          search={search}
          onNavigate={onNavigate}
          onReplaceUrl={onReplaceUrl}
          onOpenPdfSummary={onOpenPdfSummary}
        />
      );
    default:
      return <HomePage onNavigate={onNavigate} />;
  }
}

function HubRouteView({
  route,
  search,
  onNavigate,
  onReplaceUrl,
  onOpenPdfSummary,
  onOpenDoc,
}: {
  route: HubRoute;
  search: string;
  onNavigate: (to: string) => void;
  onReplaceUrl: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  if (isToolRoute(route)) {
    return (
      <ToolRouteView
        routeName={route.name}
        search={search}
        onNavigate={onNavigate}
        onOpenDoc={onOpenDoc}
      />
    );
  }
  if (route.name === "herramientas") {
    return <HerramientasPage onNavigate={onNavigate} />;
  }
  if (route.name === "asistente") {
    return (
      <AsistentePage
        search={search}
        onNavigate={onNavigate}
        onReplaceUrl={onReplaceUrl}
        onOpenPdfSummary={onOpenPdfSummary}
      />
    );
  }
  return (
    <HubEntityRouteView
      route={route}
      search={search}
      onNavigate={onNavigate}
      onReplaceUrl={onReplaceUrl}
      onOpenPdfSummary={onOpenPdfSummary}
    />
  );
}

export default function App() {
  const { route, search, navigate, replaceUrl } = useHubRouter();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [pdfRequest, setPdfRequest] = useState<PdfSummaryRequest | null>(null);
  const [docRequest, setDocRequest] = useState<OfficialDocRequest | null>(null);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((data) => {
        if (active) {
          setHealth(data);
        }
      })
      .catch(() => {
        if (active) {
          setHealth(OFFLINE_HEALTH);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const paneKind =
    route.name === "asistente" ? "asistente" : isToolRoute(route) ? "explorer" : "hub";
  const activeToolHref = isToolRoute(route) ? `/${route.name}` : undefined;

  return (
    <AppShell
      health={health}
      activeNavHref={routeToNavHref(route)}
      activeToolHref={activeToolHref}
      paneKind={paneKind}
      onNavigate={navigate}
    >
      <HubRouteView
        route={route}
        search={search}
        onNavigate={navigate}
        onReplaceUrl={replaceUrl}
        onOpenPdfSummary={setPdfRequest}
        onOpenDoc={setDocRequest}
      />
      <PdfSummaryModal
        request={pdfRequest}
        onClose={() => setPdfRequest(null)}
        onAskAssistant={(question) => navigate(buildAssistantHref(question))}
      />
      <OfficialDocModal
        request={docRequest}
        onClose={() => setDocRequest(null)}
        onAskAssistant={(question, scope) => navigate(buildAssistantHref(question, scope))}
      />
    </AppShell>
  );
}
