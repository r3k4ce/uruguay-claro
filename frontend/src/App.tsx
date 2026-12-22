import { useEffect, useState } from "react";
import { fetchHealth, type HealthResponse } from "./api/client";
import AppShell from "./components/AppShell";
import { OfficialDocModal, type OfficialDocRequest } from "./components/OfficialDocModal";
import type { PdfSummaryRequest } from "./components/pdfModalContext";
import { PdfSummaryModal } from "./components/PdfSummaryModal";
import { AsistentePage } from "./pages/AsistentePage";
import { CalculadorasPage } from "./pages/CalculadorasPage";
import { CatalogoPage } from "./pages/CatalogoPage";
import { EscritosPage } from "./pages/EscritosPage";
import { HerramientasPage } from "./pages/HerramientasPage";
import { HomePage } from "./pages/HomePage";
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
import { SemanaPage } from "./pages/SemanaPage";
import { ToolPlaceholderPage } from "./pages/ToolPlaceholderPage";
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

const WAVE_3B_ROUTES = new Set([
  "semana",
  "calculadoras",
  "escritos",
  "leyes",
  "presupuesto",
  "parlamento",
  "catalogo",
]);

function Wave3bRouteView({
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
  switch (routeName) {
    case "leyes":
      return <LeyesPage onNavigate={onNavigate} />;
    case "presupuesto":
      return <PresupuestoPage onNavigate={onNavigate} />;
    case "catalogo":
      return <CatalogoPage onNavigate={onNavigate} />;
    case "parlamento":
      return <ParlamentoPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />;
    case "semana":
      return <SemanaPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />;
    case "escritos":
      return <EscritosPage onNavigate={onNavigate} />;
    case "calculadoras":
    default:
      return <CalculadorasPage search={search} onNavigate={onNavigate} />;
  }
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
    if (WAVE_3B_ROUTES.has(route.name)) {
      return (
        <Wave3bRouteView
          routeName={route.name}
          search={search}
          onNavigate={onNavigate}
          onOpenDoc={onOpenDoc}
        />
      );
    }
    return <ToolPlaceholderPage routeName={route.name} onNavigate={onNavigate} />;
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
    route.name === "asistente"
      ? "asistente"
      : isToolRoute(route) && WAVE_3B_ROUTES.has(route.name)
        ? "explorer"
        : "hub";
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
