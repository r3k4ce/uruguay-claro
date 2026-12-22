import { useEffect, useState } from "react";
import { fetchHealth, type HealthResponse } from "./api/client";
import AppShell from "./components/AppShell";
import type { PdfSummaryRequest } from "./components/pdfModalContext";
import { PdfSummaryModal } from "./components/PdfSummaryModal";
import { AsistentePage } from "./pages/AsistentePage";
import { HerramientasPage } from "./pages/HerramientasPage";
import { HomePage } from "./pages/HomePage";
import { JutepPage } from "./pages/JutepPage";
import { OrganismoPage } from "./pages/OrganismoPage";
import { OrganismosPage } from "./pages/OrganismosPage";
import { PersonaPage } from "./pages/PersonaPage";
import { PersonasPage } from "./pages/PersonasPage";
import { ProveedorPage } from "./pages/ProveedorPage";
import { ProveedoresPage } from "./pages/ProveedoresPage";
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
}: {
  route: HubRoute;
  search: string;
  onNavigate: (to: string) => void;
  onReplaceUrl: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  if (isToolRoute(route)) {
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

  return (
    <AppShell
      health={health}
      activeNavHref={routeToNavHref(route)}
      paneKind={route.name === "asistente" ? "asistente" : "hub"}
      onNavigate={navigate}
    >
      <HubRouteView
        route={route}
        search={search}
        onNavigate={navigate}
        onReplaceUrl={replaceUrl}
        onOpenPdfSummary={setPdfRequest}
      />
      <PdfSummaryModal
        request={pdfRequest}
        onClose={() => setPdfRequest(null)}
        onAskAssistant={(question) => navigate(buildAssistantHref(question))}
      />
    </AppShell>
  );
}
