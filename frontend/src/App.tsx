import { useEffect, useState } from "react";
import { fetchHealth, type HealthResponse } from "./api/client";
import AppShell from "./components/AppShell";
import type { PdfSummaryRequest } from "./components/pdfModalContext";
import { PdfSummaryModal } from "./components/PdfSummaryModal";
import { HomePage } from "./pages/HomePage";
import { JutepPage } from "./pages/JutepPage";
import { OrganismoPage } from "./pages/OrganismoPage";
import { OrganismosPage } from "./pages/OrganismosPage";
import { PersonaPage } from "./pages/PersonaPage";
import { PersonasPage } from "./pages/PersonasPage";
import { ProveedorPage } from "./pages/ProveedorPage";
import { ProveedoresPage } from "./pages/ProveedoresPage";
import { routeToNavHref, useHubRouter, type HubRoute } from "./router";

const OFFLINE_HEALTH: HealthResponse = {
  status: "offline",
  project: "uruguay-claro",
};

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
  }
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
    <AppShell health={health} activeNavHref={routeToNavHref(route)} onNavigate={navigate}>
      <HubRouteView
        route={route}
        search={search}
        onNavigate={navigate}
        onReplaceUrl={replaceUrl}
        onOpenPdfSummary={setPdfRequest}
      />
      <PdfSummaryModal request={pdfRequest} onClose={() => setPdfRequest(null)} />
    </AppShell>
  );
}
