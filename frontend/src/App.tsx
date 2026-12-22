import { useEffect, useState } from "react";
import { fetchHealth, type HealthResponse } from "./api/client";
import AppShell from "./components/AppShell";
import { HubLink } from "./components/HubLink";
import type { PdfSummaryRequest } from "./components/pdfModalContext";
import { PdfSummaryModal } from "./components/PdfSummaryModal";
import { HomePage } from "./pages/HomePage";
import { JutepPage } from "./pages/JutepPage";
import { OrganismosPage } from "./pages/OrganismosPage";
import { PersonasPage } from "./pages/PersonasPage";
import { ProveedoresPage } from "./pages/ProveedoresPage";
import { routeToNavHref, useHubRouter, type HubRoute } from "./router";

const OFFLINE_HEALTH: HealthResponse = {
  status: "offline",
  project: "uruguay-claro",
};

function placeholderTitle(route: HubRoute): string {
  switch (route.name) {
    case "organismo":
      return `Ficha de organismo: ${route.slug}`;
    case "proveedor":
      return `Ficha de proveedor: ${route.rut}`;
    case "persona":
      return `Ficha de legislador: ${route.slug}`;
    default:
      return "Uruguay Claro";
  }
}

function PendingRouteView({
  route,
  onNavigate,
}: {
  route: HubRoute;
  onNavigate: (to: string) => void;
}) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-8 shadow-xs">
      <h1 className="text-xl font-semibold text-slate-900">{placeholderTitle(route)}</h1>
      <p className="mt-2 text-sm text-slate-600">
        Esta ficha detallada se migrará en la Oleada 2c del Hito 2.
      </p>
      <HubLink
        href="/"
        onNavigate={onNavigate}
        className="mt-4 inline-flex rounded-full border border-slate-300 px-4 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
      >
        Volver al inicio
      </HubLink>
    </section>
  );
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
  switch (route.name) {
    case "home":
      return <HomePage onNavigate={onNavigate} />;
    case "organismos":
      return <OrganismosPage onNavigate={onNavigate} />;
    case "proveedores":
      return <ProveedoresPage search={search} onNavigate={onNavigate} />;
    case "personas":
      return <PersonasPage onNavigate={onNavigate} />;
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
      return <PendingRouteView route={route} onNavigate={onNavigate} />;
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
